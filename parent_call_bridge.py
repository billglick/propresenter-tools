#!/usr/bin/env python3
"""ProPresenter Tools — Parent Call bridge: texted code -> ProPresenter.

Part of ProPresenter Tools (the now-playing bridge in this folder,
formerly SongProp, is the other tool). A parent or children's-ministry
worker texts a short code (3-4 letters or digits) to a phone
number; this bridge
extracts the code and triggers a ProPresenter Message that shows the
code on the audience screen for a fixed time (default 2 minutes),
then clears it. Codes are shown one at a time, first in first out,
each for its full display time.

Two ways in (config "source"):
    webhook  a tiny local web endpoint a Twilio number points at
             (instant; about $1/month for the number)
    imap     polls an inbox for Google Voice's forwarded text emails
             (free, but slower and more fragile)

Standard library only: any Mac or Windows machine with Python 3.9+
can run it, nothing to install.

Usage:
    python3 parent_call_bridge.py              run the bridge
    python3 parent_call_bridge.py --test 1234  simulate a text with
                                               that code (booth test,
                                               no phone needed)
    python3 parent_call_bridge.py --dry-run    log the ProPresenter
                                               calls instead of
                                               making them
    python3 parent_call_bridge.py --selftest   run the built-in tests
                                               against a mock
                                               ProPresenter

Configuration lives in parent-call-config.json next to this script;
copy parent-call-config.example.json and fill it in. See
PARENT_CALL_README.md.
"""

import email
import imaplib
import json
import os
import queue
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from email import policy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(HERE, "parent-call-config.json")

DEFAULT_CODE_REGEX = r"\b([A-Za-z0-9]{3,4})\b"


def _make_logger(log_file=None):
    lock = threading.Lock()

    def log(message):
        line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {message}"
        with lock:
            print(line, flush=True)
            if log_file:
                try:
                    with open(log_file, "a") as f:
                        f.write(line + "\n")
                except OSError:
                    pass

    return log


log = _make_logger()


def load_config(path=CONFIG_PATH):
    if not os.path.exists(path):
        sys.exit(
            f"{os.path.basename(path)} not found. Copy "
            "parent-call-config.example.json to parent-call-config.json "
            "next to this script and fill it in (see "
            "PARENT_CALL_README.md).")
    with open(path) as f:
        cfg = json.load(f)
    if not cfg.get("propresenter_port"):
        sys.exit("config is missing 'propresenter_port' "
                 "(see PARENT_CALL_README.md).")
    cfg.setdefault("propresenter_host", "127.0.0.1")
    cfg.setdefault("message_name", "Parent Call")
    cfg.setdefault("code_token", "Code")
    cfg.setdefault("source", "webhook")
    cfg.setdefault("webhook_host", "127.0.0.1")
    cfg.setdefault("webhook_port", 8766)
    cfg.setdefault("webhook_path", "/sms")
    cfg.setdefault("imap_host", "imap.gmail.com")
    cfg.setdefault("imap_port", 993)
    cfg.setdefault("imap_folder", "INBOX")
    cfg.setdefault("imap_poll_seconds", 20)
    cfg.setdefault("display_seconds", 120)
    cfg.setdefault("code_regex", DEFAULT_CODE_REGEX)
    cfg.setdefault("uppercase_code", True)
    cfg.setdefault("dedupe_seconds", 120)
    cfg.setdefault("rate_limit_max", 5)
    cfg.setdefault("rate_limit_window_seconds", 600)
    cfg.setdefault("trigger_retries", 3)
    cfg.setdefault("log_file", None)
    return cfg


# ------------------------------------------------------------- ProPresenter

class ProPresenter:
    """Same approach as the ProPresenter Tools now-playing bridge:
    find the message by name via GET /v1/messages, fill its token by
    POST /v1/message/<id>/trigger, hide it with GET .../clear."""

    def __init__(self, cfg, dry_run=False):
        self.base = (f"http://{cfg['propresenter_host']}:"
                     f"{cfg['propresenter_port']}")
        self.cfg = cfg
        self.dry_run = dry_run
        self.message_id = None

    def _request(self, method, path, body=None):
        if self.dry_run:
            log(f"DRY-RUN ProPresenter {method} {path} "
                f"body={json.dumps(body) if body is not None else ''}")
            return [{"id": {"name": self.cfg["message_name"],
                            "uuid": "dry-run"}}] if path == "/v1/messages" \
                else None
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
        raise RuntimeError(
            f"No ProPresenter message named '{self.cfg['message_name']}'. "
            f"Messages found: {names}. Create it in ProPresenter (see "
            f"PARENT_CALL_README.md) or fix 'message_name' in the config.")

    def show(self, code):
        tokens = [{"name": self.cfg["code_token"],
                   "text": {"text": code}}]
        self._request("POST", f"/v1/message/{self.message_id}/trigger",
                      tokens)

    def clear(self):
        self._request("GET", f"/v1/message/{self.message_id}/clear")


# ------------------------------------------------------- extraction / gates

class CodeGate:
    """Extracts codes from message text and applies the dedupe and
    rate-limit rules. Only text matching the configured code pattern
    ever reaches the screen, and only the code itself is shown."""

    def __init__(self, cfg):
        self.pattern = re.compile(cfg["code_regex"])
        self.uppercase = cfg.get("uppercase_code", True)
        self.dedupe_seconds = cfg["dedupe_seconds"]
        self.rate_max = cfg["rate_limit_max"]
        self.rate_window = cfg["rate_limit_window_seconds"]
        self._seen = {}    # (sender, code) -> last accepted time
        self._sender_times = {}  # sender -> [accepted times]
        self._lock = threading.Lock()

    def extract(self, text):
        if not text:
            return None
        m = self.pattern.search(text)
        if not m:
            return None
        code = m.group(1) if m.groups() else m.group(0)
        # Normalizing here means dedupe, rate-limit keying, logging
        # and display all see the same code: with uppercase_code on,
        # "ab12" and "AB12" are one code everywhere.
        return code.upper() if self.uppercase else code

    def accept(self, sender, code, now=None):
        """Returns (True, '') or (False, reason)."""
        now = time.time() if now is None else now
        with self._lock:
            last = self._seen.get((sender, code))
            if last is not None and now - last < self.dedupe_seconds:
                return False, (f"duplicate of a code from {sender} "
                               f"within {self.dedupe_seconds}s")
            times = [t for t in self._sender_times.get(sender, [])
                     if now - t < self.rate_window]
            if len(times) >= self.rate_max:
                self._sender_times[sender] = times
                return False, (f"rate limit: {sender} already sent "
                               f"{self.rate_max} codes in "
                               f"{self.rate_window}s")
            times.append(now)
            self._sender_times[sender] = times
            self._seen[(sender, code)] = now
            return True, ""


# ------------------------------------------------------------------- bridge

class Bridge:
    def __init__(self, cfg, dry_run=False):
        self.cfg = cfg
        self.pro = ProPresenter(cfg, dry_run=dry_run)
        self.gate = CodeGate(cfg)
        self.queue = queue.Queue()
        self.stop_event = threading.Event()
        self._resolved = False

    # -- ingestion ---------------------------------------------------
    def ingest(self, sender, body):
        """Feed one incoming text (sender id + message text)."""
        code = self.gate.extract(body)
        if code is None:
            log(f"Ignored text from {sender}: no valid code in "
                f"{body!r:.80}")
            return False
        ok, reason = self.gate.accept(sender, code)
        if not ok:
            log(f"Ignored code {code} from {sender}: {reason}")
            return False
        self.queue.put(code)
        log(f"Queued code {code} from {sender} "
            f"(queue depth {self.queue.qsize()})")
        return True

    # -- ProPresenter calls with retry --------------------------------
    def _ensure_resolved(self):
        if not self._resolved:
            self.pro.resolve_message()
            self._resolved = True

    def _call_with_retries(self, action, code=None):
        attempts = max(1, self.cfg["trigger_retries"])
        for i in range(attempts):
            try:
                self._ensure_resolved()
                if action == "show":
                    self.pro.show(code)
                else:
                    self.pro.clear()
                return True
            except Exception as e:
                # ProPresenter may be down or restarting; never crash.
                self._resolved = False
                log(f"ProPresenter {action} failed (attempt "
                    f"{i + 1}/{attempts}): {e}")
                if i + 1 < attempts:
                    self.stop_event.wait(2)
        log(f"ProPresenter {action} gave up after {attempts} attempts; "
            f"continuing.")
        return False

    # -- display worker ------------------------------------------------
    def process_one(self, code, display_seconds=None):
        display_seconds = (self.cfg["display_seconds"]
                           if display_seconds is None else display_seconds)
        if self._call_with_retries("show", code):
            log(f"SHOWING code {code} for {display_seconds}s")
        else:
            log(f"Could not show code {code}; skipping its display "
                f"time.")
            return
        self.stop_event.wait(display_seconds)
        if self._call_with_retries("clear"):
            log(f"CLEARED code {code}")

    def worker_loop(self):
        while not self.stop_event.is_set():
            try:
                code = self.queue.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                self.process_one(code)
            except Exception as e:  # the worker must never die
                log(f"Worker error on code {code}: {e}")
            finally:
                self.queue.task_done()

    def start_worker(self):
        t = threading.Thread(target=self.worker_loop, daemon=True)
        t.start()
        return t

    def stop(self):
        self.stop_event.set()


# ------------------------------------------------------------------ sources

def run_webhook_server(cfg, bridge):
    path = cfg["webhook_path"]

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path != path:
                self.send_response(404)
                self.end_headers()
                return
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            ctype = self.headers.get("Content-Type") or ""
            sender, body = "", ""
            try:
                if "application/json" in ctype:
                    data = json.loads(raw.decode("utf-8", "replace"))
                    sender = str(data.get("from") or data.get("From")
                                 or "")
                    body = str(data.get("body") or data.get("Body")
                               or "")
                else:  # Twilio-style form post
                    fields = urllib.parse.parse_qs(
                        raw.decode("utf-8", "replace"))
                    sender = (fields.get("From") or [""])[0]
                    body = (fields.get("Body") or [""])[0]
            except Exception as e:
                log(f"Webhook: unparseable post ({e})")
                self.send_response(400)
                self.end_headers()
                return
            bridge.ingest(sender or "unknown", body)
            self.send_response(200)
            self.send_header("Content-Type", "text/xml")
            self.end_headers()
            self.wfile.write(b"<Response></Response>")

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(
        (cfg["webhook_host"], cfg["webhook_port"]), Handler)
    log(f"Webhook listening on http://{cfg['webhook_host']}:"
        f"{cfg['webhook_port']}{path} — point the Twilio number's "
        f"messaging webhook at this address (see README).")
    return server


def _email_text_body(msg):
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain":
                try:
                    return part.get_content()
                except Exception:
                    payload = part.get_payload(decode=True) or b""
                    return payload.decode("utf-8", "replace")
        return ""
    try:
        return msg.get_content()
    except Exception:
        payload = msg.get_payload(decode=True) or b""
        return payload.decode("utf-8", "replace")


def run_imap_poller(cfg, bridge):
    """Polls an inbox for Google Voice forwarded text emails. Voice
    forwards each text to the account's email; the message body holds
    the text. Implemented cleanly but not live-tested (no church
    credentials available at build time)."""
    for key in ("imap_user", "imap_password"):
        if not cfg.get(key):
            sys.exit(f"source 'imap' needs '{key}' in the config "
                     f"(see PARENT_CALL_README.md).")
    log(f"IMAP polling {cfg['imap_host']} folder "
        f"{cfg['imap_folder']} every {cfg['imap_poll_seconds']}s.")
    while not bridge.stop_event.is_set():
        try:
            with imaplib.IMAP4_SSL(cfg["imap_host"],
                                   cfg["imap_port"]) as imap:
                imap.login(cfg["imap_user"], cfg["imap_password"])
                imap.select(cfg["imap_folder"])
                status, data = imap.search(None, "UNSEEN")
                if status == "OK":
                    for num in (data[0] or b"").split():
                        status, fetched = imap.fetch(num, "(RFC822)")
                        if status != "OK" or not fetched:
                            continue
                        raw = next((p[1] for p in fetched
                                    if isinstance(p, tuple)), b"")
                        msg = email.message_from_bytes(
                            raw, policy=policy.default)
                        sender = str(msg.get("From") or "unknown")
                        body = _email_text_body(msg)
                        bridge.ingest(sender, body)
                        imap.store(num, "+FLAGS", "\\Seen")
        except Exception as e:  # a network blip must not kill the bridge
            log(f"IMAP poll error (will keep trying): {e}")
        bridge.stop_event.wait(cfg["imap_poll_seconds"])


# --------------------------------------------------------------------- main

def _arg_value(flag):
    if flag in sys.argv:
        i = sys.argv.index(flag)
        if i + 1 < len(sys.argv):
            return sys.argv[i + 1]
    return None


def main():
    global log
    if "--selftest" in sys.argv:
        sys.exit(run_selftest())
    cfg_path = _arg_value("--config") or CONFIG_PATH
    cfg = load_config(cfg_path)
    if cfg.get("log_file"):
        log = _make_logger(cfg["log_file"])
    dry_run = "--dry-run" in sys.argv
    bridge = Bridge(cfg, dry_run=dry_run)

    test_code = _arg_value("--test")
    if test_code is not None:
        # Booth test: show the code briefly, not for a full service-
        # length display, unless the config already asks for less.
        seconds = min(cfg["display_seconds"], 15)
        code = bridge.gate.extract(test_code)
        if code is None:
            sys.exit(f"'{test_code}' does not match the configured "
                     f"code pattern ({cfg['code_regex']}).")
        log(f"Test mode: showing code {code} for {seconds}s "
            f"(production display time is {cfg['display_seconds']}s).")
        bridge.process_one(code, display_seconds=seconds)
        log("Test done. If the code appeared on the audience screen "
            "and then cleared, the ProPresenter side is set up.")
        return

    bridge.start_worker()
    server = None
    try:
        if cfg["source"] == "webhook":
            server = run_webhook_server(cfg, bridge)
            server.serve_forever()
        elif cfg["source"] == "imap":
            run_imap_poller(cfg, bridge)
        else:
            sys.exit(f"Unknown source '{cfg['source']}' — use "
                     f"'webhook' or 'imap'.")
    except KeyboardInterrupt:
        log("Stopping.")
    finally:
        bridge.stop()
        if server is not None:
            server.shutdown()


# ----------------------------------------------------------------- selftest

def run_selftest():
    """Built-in tests: parser/gate checks plus an end-to-end run
    against a mock ProPresenter HTTP server. No real ProPresenter,
    phone number, or credentials needed."""
    failures = []

    def check(name, cond, detail=""):
        print(f"{'PASS' if cond else 'FAIL'}  {name}"
              f"{' — ' + detail if detail and not cond else ''}")
        if not cond:
            failures.append(name)

    cfg = {
        "propresenter_host": "127.0.0.1",
        "message_name": "Parent Call",
        "code_token": "Code",
        "display_seconds": 3,
        "code_regex": DEFAULT_CODE_REGEX,
        "uppercase_code": True,
        "dedupe_seconds": 120,
        "rate_limit_max": 5,
        "rate_limit_window_seconds": 600,
        "trigger_retries": 3,
    }

    # ---- parser / gate unit checks --------------------------------
    gate = CodeGate(cfg)
    check("plain digit code", gate.extract("1234") == "1234")
    check("3-digit code", gate.extract("742") == "742")
    check("letter+digit code uppercased",
          gate.extract("ab12") == "AB12")
    check("mixed-case code normalized",
          gate.extract("Ab12") == "AB12")
    check("all-letter code", gate.extract("KIDS") == "KIDS")
    check("code after a long word",
          gate.extract("pickup 4321") == "4321")
    check("no code", gate.extract("welcome everybody") is None)
    check("2 chars is not a code", gate.extract("A7") is None)
    check("5-char token is not a code",
          gate.extract("ABC12") is None)
    check("long number is not a code",
          gate.extract("5551234567") is None)
    check("empty text", gate.extract("") is None)

    ok, _ = gate.accept("+15550001111", "1234", now=1000.0)
    check("first code accepted", ok)
    ok, reason = gate.accept("+15550001111", "1234", now=1030.0)
    check("duplicate within window rejected", not ok, reason)
    ok, _ = gate.accept("+15550001111", "1234", now=1000.0 + 121)
    check("same code after dedupe window accepted", ok)
    ok, _ = gate.accept("+15550002222", "1234", now=1030.0)
    check("same code, different sender accepted", ok)
    for i in range(5):
        gate.accept("+15550003333", f"200{i}", now=2000.0 + i)
    ok, reason = gate.accept("+15550003333", "2009", now=2006.0)
    check("rate limit rejects 6th code in window", not ok, reason)

    # Case handling: with uppercase_code on, "ab12" and "AB12" are
    # the same code, so the second send inside the window dedupes.
    code_a = gate.extract("ab12")
    ok, _ = gate.accept("+15550004444", code_a, now=3000.0)
    check("lowercase code accepted as AB12", ok and code_a == "AB12")
    code_b = gate.extract("AB12")
    ok, reason = gate.accept("+15550004444", code_b, now=3030.0)
    check("same code in other case is a duplicate", not ok, reason)

    gate_off = CodeGate(dict(cfg, uppercase_code=False))
    check("uppercase off preserves case",
          gate_off.extract("ab12") == "ab12")

    # ---- end-to-end against a mock ProPresenter --------------------
    calls = []

    class MockHandler(BaseHTTPRequestHandler):
        def _reply(self, obj=None):
            body = json.dumps(obj).encode() if obj is not None else b""
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/v1/messages":
                self._reply([{"id": {"name": "Parent Call",
                                     "uuid": "mock-uuid"}}])
            elif self.path == "/v1/message/mock-uuid/clear":
                calls.append(("clear", None))
                self._reply()
            else:
                self.send_response(404)
                self.end_headers()

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            if self.path == "/v1/message/mock-uuid/clear":
                calls.append(("clear", None))
                self._reply()
                return
            if self.path == "/v1/message/mock-uuid/trigger":
                tokens = json.loads(raw.decode() or "[]")
                code = tokens[0]["text"]["text"] if tokens else None
                calls.append(("trigger", code))
                self._reply()
                return
            self.send_response(404)
            self.end_headers()

        def log_message(self, *args):
            pass

    mock = ThreadingHTTPServer(("127.0.0.1", 0), MockHandler)
    threading.Thread(target=mock.serve_forever, daemon=True).start()
    cfg["propresenter_port"] = mock.server_address[1]

    bridge = Bridge(cfg)
    bridge.start_worker()
    t0 = time.time()
    bridge.ingest("+15550001111", "1234")
    bridge.ingest("+15550002222", "9876")
    bridge.queue.join()
    # wait for the second clear to land
    deadline = time.time() + 15
    while time.time() < deadline and \
            [c for c in calls if c[0] == "clear"].__len__() < 2:
        time.sleep(0.1)
    bridge.stop()
    mock.shutdown()
    elapsed = time.time() - t0

    expected = [("trigger", "1234"), ("clear", None),
                ("trigger", "9876"), ("clear", None)]
    check("mock saw trigger(1234) -> clear -> trigger(9876) -> clear",
          calls == expected, f"got {calls}")
    check("two full display periods elapsed (~6s)",
          5.5 <= elapsed <= 12, f"{elapsed:.1f}s")

    print()
    if failures:
        print(f"SELFTEST FAILED: {len(failures)} check(s): {failures}")
        return 1
    print("SELFTEST PASSED: all checks green.")
    return 0


if __name__ == "__main__":
    main()
