"""Unit tests for now_playing_bridge (standard-library unittest only).

Run from this folder:  python3 -m unittest discover -v

The ProPresenter side is exercised through fake_propresenter's
FakeProPresenter and a stubbed urllib — no network, no Spotify, no
ProPresenter needed.
"""

import contextlib
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

import now_playing_bridge as npb
from fake_propresenter import FakeProPresenter


def base_cfg(**overrides):
    """A config like a filled-in config.json, without the Spotify keys
    (tests add those only where the mode under test needs them)."""
    cfg = {
        "propresenter_host": "127.0.0.1",
        "propresenter_port": 50001,
        "message_name": "Now Playing",
        "title_token": "Title",
        "artist_token": "Artist",
        "poll_seconds": 5,
        "hide_after_polls": 2,
        "message_theme": "",
    }
    cfg.update(overrides)
    return cfg


def theme_groups(*names):
    """Builds a /v1/themes-style group tree containing one group with the
    named themes (the API nests themes inside groups)."""
    return [{
        "id": {"uuid": "group-1", "name": "Group", "index": 0},
        "themes": [{"id": {"uuid": f"theme-{i}", "name": name, "index": i},
                    "slides": []} for i, name in enumerate(names)],
        "groups": [],
    }]


def now_playing_message():
    """A message list entry as GET /v1/messages would return it."""
    return {"id": {"uuid": "m-1", "name": "Now Playing", "index": 0}}


def fake_urlopen_response(body=b"{}"):
    """A stand-in for the object urllib.request.urlopen returns: usable as
    a context manager, with .read() and .status."""
    resp = mock.MagicMock()
    resp.__enter__.return_value.read.return_value = body
    resp.__enter__.return_value.status = 200
    return resp


def token_ok_response():
    return fake_urlopen_response(
        json.dumps({"access_token": "at", "expires_in": 3600}).encode())


def http_error(code, headers=None):
    return urllib.error.HTTPError(
        "https://api.spotify.com", code, "err", headers or {}, None)


class FakeSource:
    """Stands in for Spotify: returns each outcome in turn — a (title,
    artist) tuple to show, None for idle, or an exception to raise."""

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)

    def now_playing(self):
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


# ------------------------------------------------------------ apply_poll

class TestApplyPoll(unittest.TestCase):
    def setUp(self):
        self.pro = FakeProPresenter()
        self.cfg = {"hide_after_polls": 2}

    def test_new_song_shows(self):
        shown, quiet = npb.apply_poll(
            ("Song", "Artist"), None, 0, self.pro, self.cfg)
        self.assertEqual(shown, ("Song", "Artist"))
        self.assertEqual(quiet, 0)
        self.assertEqual(self.pro.calls("show"),
                         [("show", "Song", "Artist")])

    def test_same_song_does_not_reshow(self):
        shown, _ = npb.apply_poll(
            ("Song", "Artist"), ("Song", "Artist"), 0, self.pro, self.cfg)
        self.assertEqual(shown, ("Song", "Artist"))
        self.assertEqual(self.pro.calls("show"), [])

    def test_song_change_shows_new(self):
        npb.apply_poll(("A", "X"), None, 0, self.pro, self.cfg)
        shown, _ = npb.apply_poll(
            ("B", "Y"), ("A", "X"), 0, self.pro, self.cfg)
        self.assertEqual(shown, ("B", "Y"))
        self.assertEqual(len(self.pro.calls("show")), 2)

    def test_hides_after_hide_after_polls_quiet_polls(self):
        shown, quiet = npb.apply_poll(
            ("Song", "Artist"), None, 0, self.pro, self.cfg)
        shown, quiet = npb.apply_poll(None, shown, quiet, self.pro, self.cfg)
        self.assertEqual(self.pro.calls("hide"), [])  # 1 quiet: not yet
        shown, quiet = npb.apply_poll(None, shown, quiet, self.pro, self.cfg)
        self.assertIsNone(shown)
        self.assertEqual(self.pro.calls("hide"), [("hide",)])

    def test_no_spurious_hide_when_nothing_shown(self):
        shown, quiet = npb.apply_poll(None, None, 5, self.pro, self.cfg)
        self.assertEqual(self.pro.calls("hide"), [])

    def test_quiet_counter_resets_when_playing(self):
        shown, quiet = npb.apply_poll(
            ("Song", "Artist"), None, 0, self.pro, self.cfg)
        shown, quiet = npb.apply_poll(None, shown, quiet, self.pro, self.cfg)
        shown, quiet = npb.apply_poll(
            ("Song", "Artist"), shown, quiet, self.pro, self.cfg)
        self.assertEqual(quiet, 0)
        self.assertEqual(self.pro.calls("hide"), [])


# ------------------------------------------------------------ load_config

class TestLoadConfig(unittest.TestCase):
    def write_cfg(self, content):
        fd, path = tempfile.mkstemp(suffix=".json")
        with os.fdopen(fd, "w") as f:
            f.write(content)
        self.addCleanup(os.remove, path)
        return path

    def test_missing_file_exits_with_clean_message(self):
        with mock.patch.object(npb, "CONFIG_PATH", "/nonexistent/x.json"):
            with self.assertRaises(SystemExit) as cm:
                npb.load_config()
        self.assertIn("config.json not found", str(cm.exception))

    def test_defaults_applied_without_requiring_mode_keys(self):
        path = self.write_cfg("{}")
        with mock.patch.object(npb, "CONFIG_PATH", path):
            cfg = npb.load_config()
        self.assertEqual(cfg["propresenter_host"], "127.0.0.1")
        self.assertEqual(cfg["message_name"], "Now Playing")
        self.assertEqual(cfg["title_token"], "Title")
        self.assertEqual(cfg["artist_token"], "Artist")
        self.assertEqual(cfg["poll_seconds"], 5)
        self.assertEqual(cfg["hide_after_polls"], 2)
        self.assertEqual(cfg["message_theme"], "")

    def test_poll_seconds_as_string_exits(self):
        path = self.write_cfg('{"poll_seconds": "5"}')
        with mock.patch.object(npb, "CONFIG_PATH", path):
            with self.assertRaises(SystemExit) as cm:
                npb.load_config()
        self.assertIn("poll_seconds", str(cm.exception))

    def test_poll_seconds_zero_exits(self):
        path = self.write_cfg('{"poll_seconds": 0}')
        with mock.patch.object(npb, "CONFIG_PATH", path):
            with self.assertRaises(SystemExit):
                npb.load_config()

    def test_bool_hide_after_polls_exits(self):
        path = self.write_cfg('{"hide_after_polls": true}')
        with mock.patch.object(npb, "CONFIG_PATH", path):
            with self.assertRaises(SystemExit):
                npb.load_config()

    def test_float_poll_seconds_is_accepted(self):
        path = self.write_cfg('{"poll_seconds": 2.5}')
        with mock.patch.object(npb, "CONFIG_PATH", path):
            cfg = npb.load_config()
        self.assertEqual(cfg["poll_seconds"], 2.5)

    def test_example_config_loads_with_its_comments(self):
        example = os.path.join(os.path.dirname(__file__),
                               "config.example.json")
        with mock.patch.object(npb, "CONFIG_PATH", example):
            cfg = npb.load_config()
        self.assertEqual(cfg["spotify_client_id"],
                         "from your Spotify developer app")
        self.assertEqual(cfg["propresenter_port"], 50001)
        self.assertEqual(cfg["message_name"], "Now Playing")
        self.assertEqual(cfg["title_token"], "Title")
        self.assertEqual(cfg["artist_token"], "Artist")
        self.assertEqual(cfg["message_theme"], "")
        self.assertEqual(cfg["poll_seconds"], 5)
        self.assertEqual(cfg["hide_after_polls"], 2)

    def test_comment_lines_are_ignored(self):
        path = self.write_cfg('# notes\n{\n  # more notes\n'
                              '  "poll_seconds": 3\n}\n')
        with mock.patch.object(npb, "CONFIG_PATH", path):
            cfg = npb.load_config()
        self.assertEqual(cfg["poll_seconds"], 3)

    def test_hash_inside_a_value_is_kept(self):
        path = self.write_cfg('{"message_name": "Song #1"}')
        with mock.patch.object(npb, "CONFIG_PATH", path):
            cfg = npb.load_config()
        self.assertEqual(cfg["message_name"], "Song #1")

    def test_utf8_bom_is_tolerated(self):
        fd, path = tempfile.mkstemp(suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8-sig") as f:
            f.write('{"poll_seconds": 4}')
        self.addCleanup(os.remove, path)
        with mock.patch.object(npb, "CONFIG_PATH", path):
            cfg = npb.load_config()
        self.assertEqual(cfg["poll_seconds"], 4)

    def test_invalid_json_exits_with_clean_message(self):
        path = self.write_cfg('{"poll_seconds": 5,}')  # trailing comma
        with mock.patch.object(npb, "CONFIG_PATH", path):
            with self.assertRaises(SystemExit) as cm:
                npb.load_config()
        self.assertIn("not valid JSON", str(cm.exception))

    def test_invalid_json_error_matches_file_lines(self):
        # A trailing comma in a 4-line file whose first line is a comment.
        # Pythons disagree on where to point (3.9 at the closing brace,
        # 3.14+ at the comma itself), but the reported line must be one of
        # the file's real lines -- comment handling must not shift it.
        content = '# a comment line\n{\n  "poll_seconds": 5,\n}\n'
        path = self.write_cfg(content)
        with mock.patch.object(npb, "CONFIG_PATH", path):
            with self.assertRaises(SystemExit) as cm:
                npb.load_config()
        self.assertIn("not valid JSON", str(cm.exception))
        match = re.search(r"line (\d+)", str(cm.exception))
        self.assertIsNotNone(match, str(cm.exception))
        self.assertLessEqual(int(match.group(1)), 4)
        self.assertGreaterEqual(int(match.group(1)), 3)


class TestRequireConfig(unittest.TestCase):
    def test_missing_or_empty_key_exits(self):
        with self.assertRaises(SystemExit) as cm:
            npb._require_config({"propresenter_port": 0},
                                "propresenter_port")
        self.assertIn("propresenter_port", str(cm.exception))

    def test_present_key_passes(self):
        npb._require_config({"propresenter_port": 50001},
                            "propresenter_port")


# ---------------------------------------------------------------- main()

class TestMainArguments(unittest.TestCase):
    def test_unknown_argument_exits_with_usage(self):
        argv = ["now_playing_bridge.py", "--steup"]
        with mock.patch.object(sys, "argv", argv):
            with self.assertRaises(SystemExit) as cm:
                npb.main()
        self.assertIn("Unknown argument", str(cm.exception))

    def test_setup_message_mode_runs_setup_message(self):
        cfg = base_cfg()
        argv = ["now_playing_bridge.py", "--setup-message"]
        with mock.patch.object(sys, "argv", argv), \
                mock.patch.object(npb, "load_config", return_value=cfg), \
                mock.patch.object(npb, "run_setup_message") as setup_msg:
            npb.main()
        setup_msg.assert_called_once_with(cfg)

    def test_setup_mode_requires_spotify_keys(self):
        cfg = base_cfg()  # no spotify keys
        argv = ["now_playing_bridge.py", "--setup"]
        with mock.patch.object(sys, "argv", argv), \
                mock.patch.object(npb, "load_config", return_value=cfg):
            with self.assertRaises(SystemExit) as cm:
                npb.main()
        self.assertIn("spotify_client_id", str(cm.exception))


class TestMainLoop(unittest.TestCase):
    def make_pro(self, **kwargs):
        return FakeProPresenter(cfg={"message_name": "Now Playing"},
                                messages=[now_playing_message()], **kwargs)

    def run_main(self, argv, cfg, pro, source=None, sleep_side_effect=None):
        with contextlib.ExitStack() as stack:
            for p in (
                mock.patch.object(sys, "argv",
                                  ["now_playing_bridge.py"] + argv),
                mock.patch.object(npb, "load_config", return_value=cfg),
                mock.patch.object(npb, "ProPresenter", lambda c: pro),
                mock.patch.object(npb.time, "sleep",
                                  side_effect=sleep_side_effect),
            ):
                stack.enter_context(p)
            if source is not None:
                stack.enter_context(
                    mock.patch.object(npb, "Spotify", lambda c: source))
            npb.main()

    def test_ctrlc_during_poll_sleep_hides_message(self):
        pro = self.make_pro()
        cfg = base_cfg(spotify_client_id="id", spotify_client_secret="s")
        source = FakeSource([("Song", "Artist")])
        # the poll sleep raises KeyboardInterrupt, like a real Ctrl+C
        self.run_main([], cfg, pro, source=source,
                      sleep_side_effect=KeyboardInterrupt())
        self.assertIn(("show", "Song", "Artist"), pro.events)
        self.assertIn(("hide",), pro.events)

    def test_ctrlc_during_now_playing_hides_message(self):
        pro = self.make_pro()
        cfg = base_cfg(spotify_client_id="id", spotify_client_secret="s")
        source = FakeSource([("Song", "Artist"), KeyboardInterrupt()])
        self.run_main([], cfg, pro, source=source)
        self.assertIn(("show", "Song", "Artist"), pro.events)
        self.assertIn(("hide",), pro.events)

    def test_test_mode_ctrlc_still_hides_sample(self):
        pro = self.make_pro()
        self.run_main(["--test"], base_cfg(), pro,
                      sleep_side_effect=KeyboardInterrupt())
        self.assertIn(("show", "Test Song (bridge check)", "Test Artist"),
                      pro.events)
        self.assertIn(("hide",), pro.events)

    def test_test_mode_runs_without_spotify_keys(self):
        pro = self.make_pro()
        self.run_main(["--test"], base_cfg(), pro)
        self.assertEqual(
            pro.calls("show"),
            [("show", "Test Song (bridge check)", "Test Artist")])
        self.assertIn(("hide",), pro.events)

    def test_run_mode_requires_spotify_keys(self):
        pro = self.make_pro()
        with self.assertRaises(SystemExit) as cm:
            self.run_main([], base_cfg(), pro)
        self.assertIn("spotify_client_id", str(cm.exception))

    def test_unreachable_propresenter_exits_clean_at_startup(self):
        pro = FakeProPresenter(reachable=False)
        with self.assertRaises(SystemExit) as cm:
            self.run_main([], base_cfg(), pro)
        self.assertIn("Could not reach ProPresenter", str(cm.exception))


# ---------------------------------------------------------- setup-message

class TestSetupMessage(unittest.TestCase):
    def run_setup_message(self, cfg, pro):
        with mock.patch.object(npb, "ProPresenter", lambda c: pro):
            npb.run_setup_message(cfg)
        return pro

    def test_creates_message_with_named_theme(self):
        pro = FakeProPresenter(
            theme_groups=theme_groups("Lower Third", "Lyrics"))
        self.run_setup_message(base_cfg(message_theme="Lyrics"), pro)
        creates = pro.calls("create_message")
        self.assertEqual(len(creates), 1)
        _, name, base, tokens, theme, index = creates[0]
        self.assertEqual(name, "Now Playing")
        self.assertEqual(base, "{Title} — {Artist}")
        self.assertEqual(tokens, [
            {"name": "Title", "text": {"text": ""}},
            {"name": "Artist", "text": {"text": ""}},
        ])
        self.assertEqual(theme["name"], "Lyrics")
        # the message now exists on the (fake) ProPresenter
        self.assertTrue(any((m.get("id") or {}).get("name") == "Now Playing"
                            for m in pro.messages()))

    def test_existing_message_is_left_alone(self):
        pro = FakeProPresenter(messages=[now_playing_message()],
                               theme_groups=theme_groups("Lower Third"))
        self.run_setup_message(base_cfg(), pro)
        self.assertEqual(pro.calls("create_message"), [])

    def test_single_theme_used_without_config(self):
        pro = FakeProPresenter(theme_groups=theme_groups("Only Theme"))
        self.run_setup_message(base_cfg(), pro)
        creates = pro.calls("create_message")
        self.assertEqual(len(creates), 1)
        self.assertEqual(creates[0][4]["name"], "Only Theme")

    def test_multiple_themes_require_a_choice(self):
        pro = FakeProPresenter(theme_groups=theme_groups("A", "B"))
        with self.assertRaises(SystemExit) as cm:
            self.run_setup_message(base_cfg(), pro)
        self.assertIn("message_theme", str(cm.exception))
        self.assertEqual(pro.calls("create_message"), [])

    def test_named_theme_not_found_exits_listing_themes(self):
        pro = FakeProPresenter(theme_groups=theme_groups("A"))
        with self.assertRaises(SystemExit) as cm:
            self.run_setup_message(base_cfg(message_theme="Nope"), pro)
        self.assertIn("No ProPresenter theme named 'Nope'",
                      str(cm.exception))

    def test_no_themes_exits_with_guidance(self):
        pro = FakeProPresenter(theme_groups=[])
        with self.assertRaises(SystemExit) as cm:
            self.run_setup_message(base_cfg(), pro)
        self.assertIn("no themes", str(cm.exception))

    def test_unreachable_propresenter_exits_clean(self):
        pro = FakeProPresenter(reachable=False)
        with self.assertRaises(SystemExit) as cm:
            self.run_setup_message(base_cfg(), pro)
        self.assertIn("Could not reach ProPresenter", str(cm.exception))


class TestIterThemeIds(unittest.TestCase):
    def test_walks_nested_groups(self):
        groups = [{
            "id": {"uuid": "g1", "name": "G1", "index": 0},
            "themes": [{"id": {"uuid": "t1", "name": "Top", "index": 0},
                        "slides": []}],
            "groups": [{
                "id": {"uuid": "g2", "name": "G2", "index": 1},
                "themes": [{"id": {"uuid": "t2", "name": "Nested",
                                   "index": 1}, "slides": []}],
                "groups": [],
            }],
        }]
        names = [t["name"] for t in npb._iter_theme_ids(groups)]
        self.assertEqual(names, ["Top", "Nested"])


# ------------------------------------------------- ProPresenter API client

class TestProPresenterClient(unittest.TestCase):
    def make_pro(self):
        return npb.ProPresenter(base_cfg())

    def test_create_message_posts_expected_body(self):
        pro = self.make_pro()
        theme = {"uuid": "t-1", "name": "Lower Third", "index": 0}
        tokens = [{"name": "Title", "text": {"text": ""}}]
        with mock.patch("urllib.request.urlopen",
                        return_value=fake_urlopen_response()) as urlopen:
            pro.create_message("Now Playing", "{Title} — {Artist}", tokens,
                               theme, index=2)
        req = urlopen.call_args[0][0]
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(req.full_url,
                         "http://127.0.0.1:50001/v1/messages")
        body = json.loads(req.data)
        self.assertEqual(body["id"]["name"], "Now Playing")
        self.assertEqual(body["id"]["index"], 2)
        self.assertTrue(body["id"]["uuid"])
        self.assertEqual(body["message"], "{Title} — {Artist}")
        self.assertEqual(body["tokens"], tokens)
        self.assertEqual(body["theme"], theme)
        self.assertTrue(body["visible_on_network"])
        self.assertFalse(body["is_active"])

    def test_resolve_message_finds_by_name(self):
        messages = json.dumps([
            {"id": {"uuid": "other", "name": "Other", "index": 0}},
            now_playing_message(),
        ]).encode()
        pro = self.make_pro()
        with mock.patch("urllib.request.urlopen",
                        return_value=fake_urlopen_response(messages)):
            pro.resolve_message()
        self.assertEqual(pro.message_id, "m-1")

    def test_resolve_message_exits_when_missing(self):
        pro = self.make_pro()
        with mock.patch("urllib.request.urlopen",
                        return_value=fake_urlopen_response(b"[]")):
            with self.assertRaises(SystemExit) as cm:
                pro.resolve_message()
        self.assertIn("No ProPresenter message named", str(cm.exception))

    def test_show_sends_token_values(self):
        pro = self.make_pro()
        pro.message_id = "m-1"
        with mock.patch("urllib.request.urlopen",
                        return_value=fake_urlopen_response()) as urlopen:
            pro.show("My Song", "My Artist")
        req = urlopen.call_args[0][0]
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(
            req.full_url,
            "http://127.0.0.1:50001/v1/message/m-1/trigger")
        self.assertEqual(json.loads(req.data), [
            {"name": "Title", "text": {"text": "My Song"}},
            {"name": "Artist", "text": {"text": "My Artist"}},
        ])


# ------------------------------------------------------- Spotify handling

class TestSpotifyTokenHandling(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        self.token_path = os.path.join(tmp, ".spotify_token.json")
        with open(self.token_path, "w") as f:
            json.dump({"refresh_token": "rt"}, f)
        patcher = mock.patch.object(npb, "TOKEN_PATH", self.token_path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def make_spotify(self, **overrides):
        cfg = {"spotify_client_id": "id", "spotify_client_secret": "secret"}
        cfg.update(overrides)
        return npb.Spotify(cfg)

    def test_missing_token_file_exits_clean(self):
        os.remove(self.token_path)
        with self.assertRaises(SystemExit) as cm:
            self.make_spotify()
        self.assertIn("No Spotify sign-in on file", str(cm.exception))

    def test_corrupt_token_file_exits_clean(self):
        with open(self.token_path, "w") as f:
            f.write("{not json")
        with self.assertRaises(SystemExit) as cm:
            self.make_spotify()
        self.assertIn("corrupt or unreadable", str(cm.exception))

    def test_revoked_refresh_token_exits_clean(self):
        sp = self.make_spotify()
        with mock.patch("urllib.request.urlopen",
                        side_effect=http_error(400)):
            with self.assertRaises(SystemExit) as cm:
                sp._refresh()
        self.assertIn("expired or revoked", str(cm.exception))
        self.assertIn("--setup", str(cm.exception))

    def test_now_playing_bounds_retries_on_persistent_401(self):
        sp = self.make_spotify()
        responses = [token_ok_response(), http_error(401),
                     token_ok_response(), http_error(401),
                     token_ok_response(), http_error(401)]
        with mock.patch("urllib.request.urlopen",
                        side_effect=responses) as urlopen:
            with self.assertRaises(urllib.error.HTTPError):
                sp.now_playing()
        # 3 refresh + 3 now-playing attempts, then it stops (no RecursionError)
        self.assertEqual(urlopen.call_count, 6)

    def test_non_numeric_retry_after_falls_back_to_five_seconds(self):
        sp = self.make_spotify()
        err429 = http_error(429, headers={"Retry-After": "soon"})
        responses = [token_ok_response(), err429, err429, err429]
        with mock.patch("urllib.request.urlopen",
                        side_effect=responses), \
                mock.patch.object(npb.time, "sleep") as sleep_mock:
            with self.assertRaises(urllib.error.HTTPError):
                sp.now_playing()
        self.assertEqual(
            [c.args[0] for c in sleep_mock.call_args_list], [5, 5, 5])

    def test_save_refresh_token_writes_atomically(self):
        npb._save_refresh_token("new-token")
        with open(self.token_path) as f:
            self.assertEqual(json.load(f), {"refresh_token": "new-token"})
        self.assertFalse(os.path.exists(self.token_path + ".tmp"))


# --------------------------------------------------- the test double itself

class TestFakeProPresenter(unittest.TestCase):
    def test_records_show_and_hide(self):
        pro = FakeProPresenter()
        pro.show("A", "B")
        pro.hide()
        self.assertEqual(pro.events, [("show", "A", "B"), ("hide",)])

    def test_unreachable_raises_urlerror(self):
        pro = FakeProPresenter(reachable=False)
        for call in (pro.messages, pro.themes, pro.resolve_message):
            with self.assertRaises(urllib.error.URLError):
                call()

    def test_create_message_appends_to_message_list(self):
        pro = FakeProPresenter()
        theme = {"uuid": "t", "name": "T", "index": 0}
        pro.create_message("Now Playing", "{Title}", [], theme)
        names = [(m.get("id") or {}).get("name") for m in pro.messages()]
        self.assertEqual(names, ["Now Playing"])

    def test_resolve_message_finds_or_exits(self):
        pro = FakeProPresenter(cfg={"message_name": "Now Playing"},
                               messages=[now_playing_message()])
        pro.resolve_message()
        self.assertEqual(pro.message_id, "m-1")
        pro2 = FakeProPresenter(cfg={"message_name": "Nope"})
        with self.assertRaises(SystemExit):
            pro2.resolve_message()


if __name__ == "__main__":
    unittest.main()
