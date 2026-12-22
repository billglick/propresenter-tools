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
    python3 now_playing_bridge.py --setup-message
                                            one-time: create the Now
                                            Playing Message in ProPresenter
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
import uuid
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
# How long --setup waits for the browser to reach the callback before
# giving up (seconds). A sign-in that never completes should not hang forever.
SETUP_TIMEOUT_SECONDS = 300


def log(message):
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def _require_config(cfg, *keys):
    """Exits with a clean message if any of the given keys are missing or
    empty. Called per mode: --setup needs the Spotify keys, the
    ProPresenter modes need propresenter_port, and the running bridge
    needs both."""
    for key in keys:
        if not cfg.get(key):
            sys.exit(f"config.json is missing '{key}' (see README.md).")


def load_config():
    if not os.path.exists(CONFIG_PATH):
        sys.exit(
            "config.json not found. Copy config.example.json to config.json "
            "next to this script and fill it in (see README.md).")
    with open(CONFIG_PATH, encoding="utf-8-sig") as f:
        # Whole-line # comments are allowed in config.json (JSON itself has
        # none); blanking them out (rather than dropping them) keeps JSON
        # error messages pointing at the right file lines. Line terminators
        # are stripped and re-joined so the line count stays 1:1 with the
        # file.
        lines = ["" if ln.lstrip().startswith("#") else ln.rstrip("\r\n")
                 for ln in f]
    try:
        cfg = json.loads("\n".join(lines))
    except ValueError as e:
        sys.exit(
            f"config.json is not valid JSON ({e}). Fix it, or copy "
            f"config.example.json to config.json and fill it in again "
            f"(see README.md).")
    cfg.setdefault("propresenter_host", "127.0.0.1")
    cfg.setdefault("message_name", "Now Playing")
    cfg.setdefault("title_token", "Title")
    cfg.setdefault("artist_token", "Artist")
    cfg.setdefault("poll_seconds", 5)
    cfg.setdefault("hide_after_polls", 2)
    cfg.setdefault("message_theme", "")
    # A bad numeric value (e.g. "5" as a string, or 0) would otherwise crash
    # deep inside the loop as an undifferentiated "Temporary error", or
    # tight-loop the Spotify API. Fail loudly here instead.
    for key in ("poll_seconds", "hide_after_polls"):
        val = cfg[key]
        if isinstance(val, bool) or not isinstance(val, (int, float)) or val < 1:
            sys.exit(
                f"config.json '{key}' must be a number >= 1 (got {val!r}).")
    return cfg


def _save_refresh_token(refresh_token):
    """Write the refresh token atomically: temp file + os.replace, so a
    crash mid-write can never leave a truncated token file behind."""
    tmp = TOKEN_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"refresh_token": refresh_token}, f)
    os.replace(tmp, TOKEN_PATH)
    try:
        os.chmod(TOKEN_PATH, 0o600)
    except OSError:
        pass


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
    # A busy port (e.g. another copy of the bridge still running) should be
    # a clean message, not a raw OSError traceback.
    try:
        server = HTTPServer((CALLBACK_HOST, CALLBACK_PORT), Handler)
    except OSError as e:
        sys.exit(
            f"Could not start the sign-in callback server on port "
            f"{CALLBACK_PORT} ({e}). Is another copy of the bridge already "
            f"running? Close it and run --setup again.")
    # Don't wait forever if the browser never reaches the callback. With a
    # socket timeout, handle_request() returns periodically when no request
    # arrives, so the deadline below gets checked between calls.
    server.socket.settimeout(5)
    deadline = time.time() + SETUP_TIMEOUT_SECONDS
    try:
        webbrowser.open(url)
        while state["code"] is None and state["error"] is None:
            if time.time() >= deadline:
                sys.exit(
                    "Spotify sign-in timed out — the browser never reached "
                    "the callback. Run --setup again.")
            server.handle_request()
    finally:
        server.server_close()
    if state["error"] or not state["code"]:
        sys.exit(f"Spotify sign-in did not complete: {state['error']}")
    # The token exchange is the most common first-run failure (usually a
    # Redirect URI mismatch); name the cause instead of printing a traceback.
    try:
        tokens = _spotify_token_request(cfg, {
            "grant_type": "authorization_code",
            "code": state["code"],
            "redirect_uri": REDIRECT_URI,
        })
    except urllib.error.HTTPError as e:
        if e.code == 400:
            sys.exit(
                "Spotify rejected the sign-in (HTTP 400). The most common "
                "cause is a Redirect URI mismatch — in the app's settings it "
                f"must be exactly '{REDIRECT_URI}'. Check that, then run "
                "--setup again.")
        if e.code == 401:
            sys.exit(
                "Spotify rejected the client credentials (HTTP 401). Check "
                "spotify_client_id / spotify_client_secret in config.json.")
        raise
    if "refresh_token" not in tokens:
        sys.exit(f"Spotify did not return a refresh token: {tokens}")
    _save_refresh_token(tokens["refresh_token"])
    log("Spotify sign-in saved. Setup is done; run the bridge with no "
        "arguments.")


class Spotify:
    def __init__(self, cfg):
        self.cfg = cfg
        if not os.path.exists(TOKEN_PATH):
            sys.exit("No Spotify sign-in on file. Run once with --setup.")
        # A truncated or corrupt token file should be a clean message, not a
        # raw JSONDecodeError/KeyError traceback at startup.
        try:
            with open(TOKEN_PATH) as f:
                self.refresh_token = json.load(f)["refresh_token"]
        except (ValueError, KeyError, OSError) as e:
            sys.exit(
                f"Spotify sign-in file is corrupt or unreadable ({e}). "
                f"Run once with --setup again.")
        self.access_token = None
        self.expires_at = 0

    def _refresh(self):
        # A revoked or expired refresh token is a permanent failure, but it
        # used to retry forever as an undifferentiated "Temporary error".
        try:
            tokens = _spotify_token_request(self.cfg, {
                "grant_type": "refresh_token",
                "refresh_token": self.refresh_token,
            })
        except urllib.error.HTTPError as e:
            if e.code in (400, 401):
                sys.exit(
                    "Spotify sign-in expired or revoked — run once with "
                    f"--setup again. (Spotify returned HTTP {e.code}.)")
            raise
        self.access_token = tokens["access_token"]
        self.expires_at = time.time() + tokens.get("expires_in", 3600) - 60
        if "refresh_token" in tokens:  # Spotify sometimes rotates it
            self.refresh_token = tokens["refresh_token"]
            _save_refresh_token(self.refresh_token)

    def now_playing(self):
        """Returns (title, artist) while a track is playing, else None."""
        # The 401/429 paths used to recurse with no attempt cap, so a
        # persistent failure could spin until RecursionError. Bounded now; on
        # exhaustion the error is re-raised for the main loop's retry handling.
        last_err = None
        for _attempt in range(3):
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
                last_err = e
                if e.code == 401:
                    self.access_token = None
                    continue
                if e.code == 429:
                    # A non-numeric Retry-After header shouldn't crash.
                    try:
                        wait = int(e.headers.get("Retry-After", "5"))
                    except (TypeError, ValueError):
                        wait = 5
                    log(f"Spotify rate limit; waiting {wait}s.")
                    time.sleep(wait)
                    continue
                raise
            item = data.get("item")
            if not item or not data.get("is_playing"):
                return None
            if data.get("currently_playing_type") == "episode":
                show = (item.get("show") or {}).get("name", "")
                return item.get("name", ""), show
            artists = ", ".join(a.get("name", "") for a in item.get("artists", []))
            return item.get("name", ""), artists
        raise last_err


# ------------------------------------------------------------ ProPresenter

def _propresenter_unreachable(cfg, error):
    return (f"Could not reach ProPresenter at {cfg['propresenter_host']}:"
            f"{cfg['propresenter_port']} ({error}). Check that "
            f"ProPresenter's Network API is on (Preferences -> Network) and "
            f"that propresenter_port matches. See README.md.")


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

    def messages(self):
        """Returns the list of configured Messages (GET /v1/messages)."""
        return self._request("GET", "/v1/messages") or []

    def themes(self):
        """Returns ProPresenter's theme groups (GET /v1/themes). Themes
        sit inside a nested group tree — see _iter_theme_ids()."""
        return self._request("GET", "/v1/themes") or []

    def create_message(self, name, base_string, tokens, theme, index=0):
        """Creates a Message (POST /v1/messages) with the given name, base
        text, and text tokens, attached to `theme` — a theme id object
        ({uuid, name, index}) as yielded by _iter_theme_ids()."""
        body = {
            "id": {"uuid": str(uuid.uuid4()).upper(), "name": name,
                   "index": index},
            "message": base_string,
            "tokens": tokens,
            "theme": theme,
            "visible_on_network": True,
            "is_active": False,
        }
        return self._request("POST", "/v1/messages", body)

    def resolve_message(self):
        messages = self.messages()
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


def _iter_theme_ids(theme_groups):
    """Yields the id object ({uuid, name, index}) of every theme in
    ProPresenter's nested theme-group tree (GET /v1/themes)."""
    for group in theme_groups or []:
        if not isinstance(group, dict):
            continue
        for theme in group.get("themes") or []:
            if not isinstance(theme, dict):
                continue
            ident = theme.get("id") or {}
            if ident.get("name") is not None:
                yield ident
        yield from _iter_theme_ids(group.get("groups"))


def _pick_theme(cfg, theme_ids):
    """Chooses the theme for the bridge's Message: the one named by the
    optional 'message_theme' config key, the only theme if there is just
    one, or exits with guidance listing the choices."""
    names = [t.get("name") for t in theme_ids]
    wanted = cfg.get("message_theme")
    if wanted:
        for theme in theme_ids:
            if theme.get("name") == wanted:
                return theme
        sys.exit(f"No ProPresenter theme named '{wanted}'. Themes found: "
                 f"{names}. Fix 'message_theme' in config.json.")
    if not theme_ids:
        sys.exit("ProPresenter has no themes. Create one in the Theme "
                 "Editor first — the theme controls where the message text "
                 "appears and how it looks — then run --setup-message "
                 "again.")
    if len(theme_ids) == 1:
        return theme_ids[0]
    sys.exit("ProPresenter has several themes; pick one for the message by "
             "adding \"message_theme\": \"<name>\" to config.json, then run "
             f"--setup-message again. Themes found: {names}.")


def run_setup_message(cfg):
    """One-time: creates the ProPresenter Message the bridge fills in —
    named per message_name, owning the {Title}/{Artist} tokens — through
    the network API, so it does not have to be built by hand in the
    Messages editor."""
    pro = ProPresenter(cfg)
    try:
        messages = pro.messages()
        theme = _pick_theme(cfg, list(_iter_theme_ids(pro.themes())))
    except (urllib.error.URLError, OSError, ValueError) as e:
        sys.exit(_propresenter_unreachable(cfg, e))
    if any((m.get("id") or {}).get("name") == cfg["message_name"]
           for m in messages):
        log(f"A ProPresenter message named '{cfg['message_name']}' already "
            f"exists; nothing to do.")
        return
    base = f"{{{cfg['title_token']}}} — {{{cfg['artist_token']}}}"
    tokens = [
        {"name": cfg["title_token"], "text": {"text": ""}},
        {"name": cfg["artist_token"], "text": {"text": ""}},
    ]
    try:
        pro.create_message(cfg["message_name"], base, tokens, theme,
                           index=len(messages))
        created = any((m.get("id") or {}).get("name") == cfg["message_name"]
                      for m in pro.messages())
    except (urllib.error.URLError, OSError, ValueError) as e:
        sys.exit(f"ProPresenter rejected the new message ({e}). "
                 f"See README.md for creating it by hand.")
    if not created:
        sys.exit("ProPresenter accepted the request but the message did "
                 "not appear in its message list. See README.md for "
                 "creating it by hand.")
    log(f"Created the '{cfg['message_name']}' message with the "
        f"{{{cfg['title_token']}}} and {{{cfg['artist_token']}}} tokens, "
        f"using the '{theme.get('name')}' theme.")
    log("The theme controls where the text appears and how it looks; "
        "adjust it in ProPresenter (Messages -> Edit) if needed.")


def apply_poll(playing, shown_key, quiet_polls, pro, cfg):
    """One iteration of the show/hide state machine.

    `playing` is what the song source returned: a (title, artist) tuple
    while something should be on screen, or None when nothing is playing.
    Returns the updated (shown_key, quiet_polls). Extracted from main() so
    the logic is unit-testable with a fake ProPresenter (see
    fake_propresenter.py and test_now_playing_bridge.py).
    """
    if playing:
        quiet_polls = 0
        if playing != shown_key:
            pro.show(*playing)
            shown_key = playing
            log(f"Now showing: {playing[0]} — {playing[1]}")
    else:
        quiet_polls += 1
        if shown_key and quiet_polls >= cfg["hide_after_polls"]:
            pro.hide()
            shown_key = None
            log("Playback stopped; message hidden.")
    return shown_key, quiet_polls


# ------------------------------------------------------------------- main

def main():
    # A typo'd flag (e.g. --steup) used to fall through and start the live
    # bridge; reject unknown arguments up front.
    known = {"--setup", "--setup-message", "--test"}
    unknown = [a for a in sys.argv[1:] if a not in known]
    if unknown:
        sys.exit(
            f"Unknown argument(s): {', '.join(unknown)}. Usage: "
            f"now_playing_bridge.py [--setup-message | --setup | --test]  "
            f"(no argument runs the bridge).")
    cfg = load_config()
    if "--setup" in sys.argv:
        _require_config(cfg, "spotify_client_id", "spotify_client_secret")
        run_setup(cfg)
        return
    _require_config(cfg, "propresenter_port")
    if "--setup-message" in sys.argv:
        run_setup_message(cfg)
        return
    pro = ProPresenter(cfg)
    # An unreachable ProPresenter (network API off, or wrong port) used to
    # surface as a raw URLError traceback at startup.
    try:
        pro.resolve_message()
    except (urllib.error.URLError, OSError, ValueError) as e:
        sys.exit(_propresenter_unreachable(cfg, e))
    if "--test" in sys.argv:
        pro.show("Test Song (bridge check)", "Test Artist")
        log("Sample song sent to ProPresenter; clearing in 5 seconds.")
        # Ctrl+C during the wait must still hide the sample, or it would be
        # left up on the audience screen.
        try:
            time.sleep(5)
        except KeyboardInterrupt:
            pass
        pro.hide()
        log("Cleared. If the sample appeared on the audience screen, "
            "the ProPresenter side is set up.")
        return

    _require_config(cfg, "spotify_client_id", "spotify_client_secret")
    spotify = Spotify(cfg)
    shown_key = None
    quiet_polls = 0
    log("Bridge running. Watching Spotify; Ctrl+C stops it.")
    # The inter-poll sleep used to sit outside the KeyboardInterrupt handler,
    # so most Ctrl+C presses skipped the hide-on-exit. The outer try now
    # covers the whole loop (both now_playing() and the sleep); the inner
    # except Exception still logs network blips and keeps the bridge running.
    try:
        while True:
            try:
                playing = spotify.now_playing()
                shown_key, quiet_polls = apply_poll(
                    playing, shown_key, quiet_polls, pro, cfg)
            except Exception as e:  # a network blip must not kill the bridge
                log(f"Temporary error (will keep trying): {e}")
            time.sleep(cfg["poll_seconds"])
    except KeyboardInterrupt:
        log("Stopping.")
        if shown_key:
            try:
                pro.hide()
            except Exception:
                pass


if __name__ == "__main__":
    main()