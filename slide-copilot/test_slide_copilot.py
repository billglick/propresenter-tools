#!/usr/bin/env python3
"""Test suite for slide_copilot.py (the Slide Co-Pilot prototype).

Standard library only — no third-party test runner required, consistent
with the tool's "nothing to install" stance.

Run it any of these ways (from this tool's folder, slide-copilot/):

    python -m unittest discover -v
    python -m unittest test_slide_copilot -v
    python test_slide_copilot.py -v

The suite covers the matcher brain (normalization, song parsing, IDF
scoring, the hear() state machine), the assist-mode safety invariant
(confirm_switch), the demo harness and its report, the CLI error
handling, and the portability / robustness fixes (BOM-tolerant reads,
empty-song warnings, restricted-stdout encodings).
"""

import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import slide_copilot
from slide_copilot import (
    Library, Copilot, normalize, parse_song_text, title_from_filename,
    run_demo, write_demo_report, MATCH_THRESHOLD,
)

LIBRARY_DIR = os.path.join(HERE, "copilot-library")
REPORT_PATH = os.path.join(HERE, "copilot-demo-report.md")
SCRIPT_PATH = os.path.join(HERE, "slide_copilot.py")

SONG_A = "Morning Light Has Come"
SONG_C = "You Never Let Me Go"
SONG_D = "Quiet Waters"


def build_library():
    """The shipped demo library, read from copilot-library/."""
    return Library.from_folder(LIBRARY_DIR)


# ------------------------------------------------------------------
# Normalization
# ------------------------------------------------------------------

class TestNormalize(unittest.TestCase):
    def test_lowercases_and_strips_punctuation(self):
        self.assertEqual(normalize("Hello, World!"), ["hello", "world"])

    def test_keeps_contractions(self):
        self.assertEqual(normalize("Don't look now"),
                         ["don't", "look", "now"])

    def test_folds_typographic_apostrophe(self):
        # U+2019 (’) is normalized to the ASCII apostrophe.
        self.assertEqual(normalize("Don\u2019t"), ["don't"])

    def test_numbers_are_tokens(self):
        self.assertEqual(normalize("Rock 88"), ["rock", "88"])


# ------------------------------------------------------------------
# Song-file parsing
# ------------------------------------------------------------------

class TestTitleFromFilename(unittest.TestCase):
    def test_dashes_become_title(self):
        self.assertEqual(title_from_filename("you-never-let-me-go.txt"),
                         "You Never Let Me Go")

    def test_underscores_become_title(self):
        self.assertEqual(title_from_filename("morning_light_has_come.txt"),
                         "Morning Light Has Come")

    def test_handles_a_path(self):
        self.assertEqual(
            title_from_filename("/some/path/sing-hallelujah-to-the-king.txt"),
            "Sing Hallelujah To The King")


class TestParseSongText(unittest.TestCase):
    def test_labels_become_sections_not_slides(self):
        text = ("Verse 1:\nfirst line\nsecond line\n\n"
                "Chorus:\nchorus line\n")
        song = parse_song_text("Test", text)
        self.assertEqual(len(song.slides), 3)
        self.assertEqual(song.slides[0].section, "Verse 1")
        self.assertEqual(song.slides[0].text, "first line")
        self.assertEqual(song.slides[2].section, "Chorus")

    def test_bracket_labels(self):
        song = parse_song_text("Test", "[Bridge]\nbridge line\n")
        self.assertEqual(len(song.slides), 1)
        self.assertEqual(song.slides[0].section, "Bridge")

    def test_blank_lines_are_skipped(self):
        song = parse_song_text("Test",
                               "\n\nVerse 1:\n\nline one\n\n\nline two\n\n")
        self.assertEqual(len(song.slides), 2)


# ------------------------------------------------------------------
# Library: IDF scoring and best-slide selection
# ------------------------------------------------------------------

class TestLibraryScoring(unittest.TestCase):
    def setUp(self):
        self.lib = build_library()

    def test_exact_line_scores_one(self):
        song = self.lib.song(SONG_A)
        slide = song.slides[0]
        heard = set(normalize(slide.text))
        self.assertAlmostEqual(self.lib.score(heard, slide), 1.0)

    def test_rare_word_outweighs_common_word(self):
        # "faithfulness" appears on one slide; "the" appears on many.
        self.assertGreater(self.lib.weight.get("faithfulness", 0.0),
                           self.lib.weight.get("the", 0.0))

    def test_unknown_tokens_score_below_threshold(self):
        song = self.lib.song(SONG_A)
        slide = song.slides[0]
        heard = set(normalize("zzz qqq xyzzy plugh"))
        self.assertLess(self.lib.score(heard, slide), MATCH_THRESHOLD)

    def test_best_in_song_finds_the_exact_slide(self):
        song = self.lib.song(SONG_A)
        heard = set(normalize("Let the river run through the desert land"))
        best, score = self.lib.best_in_song(heard, song)
        self.assertIsNotNone(best)
        self.assertAlmostEqual(score, 1.0)
        self.assertEqual(best.section, "Bridge")

    def test_best_elsewhere_excludes_current_song(self):
        song_a = self.lib.song(SONG_A)
        heard = set(normalize("You never let me go, You never let me go"))
        top, score, ambiguous = self.lib.best_elsewhere(heard, song_a)
        self.assertIsNotNone(top)
        self.assertEqual(top.song.title, SONG_C)
        self.assertFalse(ambiguous)


# ------------------------------------------------------------------
# The co-pilot state machine (assist mode)
# ------------------------------------------------------------------

class TestCopilotStateMachine(unittest.TestCase):
    def setUp(self):
        self.lib = build_library()
        self.song_a = self.lib.song(SONG_A)

    def test_ontrack_advances_position(self):
        cp = Copilot(self.lib, self.song_a)
        ev = cp.hear("The morning light has come again")
        self.assertEqual(ev.kind, "ontrack")
        self.assertEqual(cp.position, 0)
        ev = cp.hear("And mercy wakes the sleeping land")
        self.assertEqual(ev.kind, "ontrack")
        self.assertEqual(cp.position, 1)

    def test_jump_within_song_is_detected(self):
        cp = Copilot(self.lib, self.song_a)
        cp.hear("The morning light has come again")
        ev = cp.hear("Let the river run through the desert land")
        self.assertEqual(ev.kind, "jump")
        self.assertEqual(ev.slide.section, "Bridge")

    def test_two_consecutive_lines_trigger_a_switch(self):
        cp = Copilot(self.lib, self.song_a)
        cp.hear("The morning light has come again")
        ev1 = cp.hear("You never let me go, You never let me go")
        self.assertEqual(ev1.kind, "candidate")
        ev2 = cp.hear("Through the fire and through the flood")
        self.assertEqual(ev2.kind, "switch")
        self.assertEqual(ev2.slide.song.title, SONG_C)

    def test_a_single_stray_line_is_forgotten(self):
        cp = Copilot(self.lib, self.song_a)
        cp.hear("The morning light has come again")
        cp.hear("You never let me go, You never let me go")  # candidate
        ev = cp.hear("And mercy wakes the sleeping land")    # back to song A
        self.assertEqual(ev.kind, "ontrack")
        self.assertIs(cp.song, self.song_a)

    def test_ambiguous_generic_line_only_watches(self):
        # "Hallelujah, hallelujah" lives in two songs; heard while in a
        # third it is ambiguous, so the co-pilot watches and suggests
        # nothing.
        song_d = self.lib.song(SONG_D)
        cp = Copilot(self.lib, song_d)
        cp.hear("Beside the quiet waters deep")
        ev = cp.hear("Hallelujah, hallelujah")
        self.assertEqual(ev.kind, "watch")
        self.assertIs(cp.song, song_d)

    def test_unrecognized_line_holds_position(self):
        cp = Copilot(self.lib, self.song_a)
        cp.hear("The morning light has come again")
        before = cp.position
        ev = cp.hear("Oh yeah, sing it out church, make some noise tonight")
        self.assertEqual(ev.kind, "unrecognized")
        self.assertEqual(cp.position, before)

    def test_confirm_switch_rejects_a_non_switch_event(self):
        # Assist-mode safety invariant: only a real switch suggestion
        # may be confirmed.
        cp = Copilot(self.lib, self.song_a)
        ev = cp.hear("The morning light has come again")  # ontrack
        self.assertEqual(ev.kind, "ontrack")
        with self.assertRaises(ValueError):
            cp.confirm_switch(ev)

    def test_confirm_switch_opens_the_new_song(self):
        cp = Copilot(self.lib, self.song_a)
        cp.hear("The morning light has come again")
        cp.hear("You never let me go, You never let me go")
        ev = cp.hear("Through the fire and through the flood")
        self.assertEqual(ev.kind, "switch")
        cp.confirm_switch(ev)
        self.assertEqual(cp.song.title, SONG_C)
        self.assertEqual(cp.position, ev.slide.index)


class TestCopilotBounds(unittest.TestCase):
    def setUp(self):
        self.lib = build_library()
        self.song_a = self.lib.song(SONG_A)

    def test_now_label_before_start(self):
        cp = Copilot(self.lib, self.song_a)
        self.assertIn("not started", cp.now_label())

    def test_predicted_next_mid_song(self):
        cp = Copilot(self.lib, self.song_a)
        cp.position = 0
        nxt = cp.predicted_next()
        self.assertIsNotNone(nxt)
        self.assertEqual(nxt.index, 1)

    def test_predicted_next_at_end_of_song_is_none(self):
        cp = Copilot(self.lib, self.song_a)
        cp.position = len(self.song_a.slides) - 1
        self.assertIsNone(cp.predicted_next())


# ------------------------------------------------------------------
# Robustness fixes: BOM handling and empty-song warnings
# ------------------------------------------------------------------

class TestLibraryRobustness(unittest.TestCase):
    def test_bom_does_not_create_a_phantom_slide(self):
        # A UTF-8 BOM must be stripped, not parsed as a lyric line that
        # shifts every slide number in the song.
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "bom-song.txt"), "w",
                      encoding="utf-8-sig") as fh:
                fh.write("Verse 1:\nFirst lyric line\n")
            lib = Library.from_folder(tmp)
            song = lib.songs[0]
            self.assertEqual(len(song.slides), 1)
            self.assertEqual(song.slides[0].section, "Verse 1")
            self.assertEqual(song.slides[0].text, "First lyric line")

    def test_empty_song_file_warns_instead_of_failing_silently(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            lib = Library.from_texts({"empty-song.txt": "Verse 1:\n\nChorus:\n"})
        self.assertEqual(len(lib.songs[0].slides), 0)
        self.assertIn("warning", err.getvalue().lower())
        self.assertIn("Empty Song", err.getvalue())


# ------------------------------------------------------------------
# The demo harness and its report
# ------------------------------------------------------------------

class TestDemo(unittest.TestCase):
    def test_demo_reads_every_line_correctly(self):
        rows, stats = run_demo(build_library())
        self.assertEqual(stats["lines"], 20)
        self.assertEqual(stats["correct"], stats["lines"])
        self.assertEqual(stats["false_alarms"], 0)
        self.assertEqual(stats["switches"], 2)
        self.assertEqual(stats["switches_confirmed"], 2)

    def test_generated_report_matches_the_committed_one(self):
        # Regression guard: the demo report committed to the repo must
        # match what the current code generates. If a change alters the
        # demo output, this fails and the report must be regenerated.
        rows, stats = run_demo(build_library())
        fd, tmp_report = tempfile.mkstemp(suffix=".md")
        os.close(fd)
        try:
            write_demo_report(rows, stats, tmp_report)
            with open(tmp_report, "rb") as fh:
                generated = fh.read()
            with open(REPORT_PATH, "rb") as fh:
                committed = fh.read()
            self.assertEqual(generated, committed)
        finally:
            os.unlink(tmp_report)


# ------------------------------------------------------------------
# CLI behavior and error handling
# ------------------------------------------------------------------

class TestCLI(unittest.TestCase):
    def test_selftest_passes(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = slide_copilot.main(["--selftest"])
        self.assertEqual(rc, 0)

    def test_selftest_rejects_the_library_flag(self):
        # --selftest --library must not be silently ignored.
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = slide_copilot.main(["--selftest", "--library", "x"])
        self.assertEqual(rc, 2)
        self.assertIn("error", err.getvalue().lower())

    def test_demo_with_a_missing_library_errors_cleanly(self):
        # No traceback: a clean message and a nonzero exit.
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = slide_copilot.main(["--demo", "--library", "/nonexistent/path"])
        self.assertEqual(rc, 2)
        self.assertNotIn("Traceback", err.getvalue())

    def test_demo_with_a_library_missing_the_start_song_errors_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copy(os.path.join(LIBRARY_DIR, "quiet-waters.txt"), tmp)
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc = slide_copilot.main(["--demo", "--library", tmp])
            self.assertEqual(rc, 2)
            self.assertNotIn("Traceback", err.getvalue())

    def test_demo_success_exits_zero_and_writes_the_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = os.path.join(tmp, "report.md")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = slide_copilot.main(["--demo", "--report", report])
            self.assertEqual(rc, 0)
            self.assertTrue(os.path.exists(report))


# ------------------------------------------------------------------
# Portability: the operator display must survive a restricted stdout
# ------------------------------------------------------------------

class TestPortability(unittest.TestCase):
    def test_demo_survives_a_restricted_stdout_encoding(self):
        # With a cp1252 stdout (the Windows redirected-output case), the
        # '♪' glyph must not crash the demo; un-encodable characters are
        # replaced instead.
        with tempfile.TemporaryDirectory() as tmp:
            report = os.path.join(tmp, "report.md")
            env = dict(os.environ)
            env["PYTHONIOENCODING"] = "cp1252"
            result = subprocess.run(
                [sys.executable, SCRIPT_PATH, "--demo", "--report", report],
                env=env, capture_output=True, cwd=HERE)
            self.assertEqual(
                result.returncode, 0,
                msg=result.stderr.decode("utf-8", "replace"))
            self.assertNotIn(b"UnicodeEncodeError", result.stderr)


if __name__ == "__main__":
    unittest.main()