#!/usr/bin/env python3
"""SongProp — Now Playing bridge: Spotify -> ProPresenter.

Polls the Spotify account's currently-playing track (Spotify's cloud
API, so the music can be playing on ANY device signed into that
account -- an iPad, another computer, the ProPresenter machine) and
pushes the song title and artist into a ProPresenter Message's tokens
over ProPresenter's network API, so the song shows as an overlay on
top of whatever slides are running. When playback stops, the message
is hidden again.

Standard library only: any Mac or Windows machine with Python 3.9+
can run it, nothing to install.

Usage:
    python3 now_playing_bridge.py --setup   one-time Spotify sign-in
    python3 now_playing_bridge.py --test    show a sample song in
                                            ProPresenter for 5 seconds
    python3 now_playing_bridge.py           run the bridge (Ctrl+C stops)

Configuration lives in config.json next to this script; copy
config.example.json to config.json and fill it in. See README.md.
"""

import base64
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(HERE, "config.json")
TOKEN_PATH = os.path.join(HERE, ".spotify_token.json")

SPOTIFY_AUTH_URL = "https://accounts.spotify.com/authorize"
SPOTIFY_TOKEN_URL = "https://accounts.spotify.com/api/token"
SPOTIFY_NOW_PLAYING_URL = "https://api.spotify.com/v1/me/player/currently-playing"
SPOTIFY_SCOPES = "user-read-currently-playing user-read-playback-state"
CALLBACK_HOST, CALLBACK_PORT, CALLBACK_PATH = "127.0.0.1", 8765, "/callback"
REDIRECT_URI = f"http://{CALLBACK_HOST}:{CALLBACK_PORT}{CALLBACK_PATH}"


def log(message):
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def load_config():
    if not os.path.exists(CONFIG_PATH):
        sys.exit(
            "config.json not found. Copy config.example.json to config.json "
            "next to this script and fill it in (see README.md).")
    with open(CONFIG_PATH) as f:
        cfg = json.load(f)
    for key in ("spotify_client_id", "spotify_client_secret",
                "propresenter_port"):
        if not cfg.get(key):
            sys.exit(f"config.json is missing '{key}' (see README.md).")
    cfg.setdefault("propresenter_host", "127.0.0.1")
    cfg.setdefault("message_name", "Now Playing")
    cfg.setdefault("title_token", "Title")
    cfg.setdefault("artist_token", "Artist")
    cfg.setdefault("poll_seconds", 5)
    cfg.setdefault("hide_after_polls", 2)
    return cfg


# ---------------------------------------------------------------- Spotify

def _spotify_token_request(cfg, params):
    body = urllib.parse.urlencode(params).encode()
    basic = base64.b64encode(
        f"{cfg['spotify_client_id']}:{cfg['spotify_client_secret']}"
        .encode()).decode()
    req = urllib.request.Request(
        SPOTIFY_TOKEN_URL, data=body, method="POST",
        headers={"Authorization": f"Basic {basic}",
                 "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.load(resp)


def run_setup(cfg):
    """One-time sign-in: opens Spotify in a browser, catches the
    redirect on a tiny local web server, saves the refresh token."""
    state = {"code": None, "error": None}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path != CALLBACK_PATH:
                self.send_response(404)
                self.end_headers()
                return
            query = urllib.parse.parse_qs(parsed.query)
            state["code"] = (query.get("code") or [None])[0]
            state["error"] = (query.get("error") or [None])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(
                b"<h1>Signed in.</h1><p>You can close this tab and "
                b"return to the bridge window.</p>")

        def log_message(self, *args):
            pass

    params = {
        "client_id": cfg["spotify_client_id"],
        "response_type": "code",
        "redirect_uri": REDIRECT_URI,
        "scope": SPOTIFY_SCOPES,
    }
    url = SPOTIFY_AUTH_URL + "?" + urllib.parse.urlencode(params)
    print("Opening Spotify sign-in in your browser.")
    print("Sign in with the CHURCH Spotify account (the one the music")
    print("is played from). If the browser does not open, paste this")
    print("address into it:")
    print("  " + url)
    server = HTTPServer((CALLBACK_HOST, CALLBACK_PORT), Handler)
    try:
        webbrowser.open(url)
        while state["code"] is None and state["error"] is None:
            server.handle_request()
    finally:
        server.server_close()
    if state["error"] or not state["code"]:
        sys.exit(f"Spotify sign-in did not complete: {state['error']}")
    tokens = _spotify_token_request(cfg, {
        "grant_type": "authorization_code",
        "code": state["code"],
        "redirect_uri": REDIRECT_URI,
    })
    if "refresh_token" not in tokens:
        sys.exit(f"Spotify did not return a refresh token: {tokens}")
    with open(TOKEN_PATH, "w") as f:
        json.dump({"refresh_token": tokens["refresh_token"]}, f)
    try:
        os.chmod(TOKEN_PATH, 0o600)
    except OSError:
        pass
    log("Spotify sign-in saved. Setup is done; run the bridge with no "
        "arguments.")


class Spotify:
    def __init__(self, cfg):
        self.cfg = cfg
        if not os.path.exists(TOKEN_PATH):
            sys.exit("No Spotify sign-in on file. Run once with --setup.")
        with open(TOKEN_PATH) as f:
            self.refresh_token = json.load(f)["refresh_token"]
        self.access_token = None
        self.expires_at = 0

    def _refresh(self):
        tokens = _spotify_token_request(self.cfg, {
            "grant_type": "refresh_token",
            "refresh_token": self.refresh_token,
        })
        self.access_token = tokens["access_token"]
        self.expires_at = time.time() + tokens.get("expires_in", 3600) - 60
        if "refresh_token" in tokens:  # Spotify sometimes rotates it
            self.refresh_token = tokens["refresh_token"]
            with open(TOKEN_PATH, "w") as f:
                json.dump({"refresh_token": self.refresh_token}, f)

    def now_playing(self):
        """Returns (title, artist) while a track is playing, else None."""
        if not self.access_token or time.time() >= self.expires_at:
            self._refresh()
        req = urllib.request.Request(
            SPOTIFY_NOW_PLAYING_URL,
            headers={"Authorization": f"Bearer {self.access_token}"})
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                if resp.status == 204:
                    return None
                data = json.load(resp)
        except urllib.error.HTTPError as e:
            if e.code == 401:
                self.access_token = None
                return self.now_playing()
            if e.code == 429:
                wait = int(e.headers.get("Retry-After", "5"))
                log(f"Spotify rate limit; waiting {wait}s.")
                time.sleep(wait)
                return self.now_playing()
            if e.code == 204:
                return None
            raise
        item = data.get("item")
        if not item or not data.get("is_playing"):
            return None
        if data.get("currently_playing_type") == "episode":
            show = (item.get("show") or {}).get("name", "")
            return item.get("name", ""), show
        artists = ", ".join(a.get("name", "") for a in item.get("artists", []))
        return item.get("name", ""), artists


# ------------------------------------------------------------ ProPresenter

class ProPresenter:
    def __init__(self, cfg):
        self.base = (f"http://{cfg['propresenter_host']}:"
                     f"{cfg['propresenter_port']}")
        self.cfg = cfg
        self.message_id = None

    def _request(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            self.base + path, data=data, method=method,
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else None

    def resolve_message(self):
        messages = self._request("GET", "/v1/messages") or []
        for entry in messages:
            ident = entry.get("id") or {}
            if ident.get("name") == self.cfg["message_name"]:
                self.message_id = ident.get("uuid") or ident.get("name")
                return
        names = [(e.get("id") or {}).get("name") for e in messages]
        sys.exit(f"No ProPresenter message named "
                 f"'{self.cfg['message_name']}'. Messages found: {names}. "
                 f"Create it in ProPresenter (see README.md) or fix "
                 f"'message_name' in config.json.")

    def show(self, title, artist):
        tokens = [
            {"name": self.cfg["title_token"], "text": {"text": title}},
            {"name": self.cfg["artist_token"], "text": {"text": artist}},
        ]
        self._request("POST", f"/v1/message/{self.message_id}/trigger",
                      tokens)

    def hide(self):
        self._request("GET", f"/v1/message/{self.message_id}/clear")


# ------------------------------------------------------------------- main

def main():
    cfg = load_config()
    if "--setup" in sys.argv:
        run_setup(cfg)
        return
    pro = ProPresenter(cfg)
    pro.resolve_message()
    if "--test" in sys.argv:
        pro.show("Test Song (bridge check)", "Test Artist")
        log("Sample song sent to ProPresenter; clearing in 5 seconds.")
        time.sleep(5)
        pro.hide()
        log("Cleared. If the sample appeared on the audience screen, "
            "the ProPresenter side is set up.")
        return

    spotify = Spotify(cfg)
    shown_key = None
    quiet_polls = 0
    log("Bridge running. Watching Spotify; Ctrl+C stops it.")
    while True:
        try:
            playing = spotify.now_playing()
            if playing:
                quiet_polls = 0
                key = playing
                if key != shown_key:
                    pro.show(*playing)
                    shown_key = key
                    log(f"Now showing: {playing[0]} — {playing[1]}")
            else:
                quiet_polls += 1
                if shown_key and quiet_polls >= cfg["hide_after_polls"]:
                    pro.hide()
                    shown_key = None
                    log("Playback stopped; message hidden.")
        except KeyboardInterrupt:
            log("Stopping.")
            if shown_key:
                try:
                    pro.hide()
                except Exception:
                    pass
            return
        except Exception as e:  # a network blip must not kill the bridge
            log(f"Temporary error (will keep trying): {e}")
        time.sleep(cfg["poll_seconds"])


if __name__ == "__main__":
    main()
