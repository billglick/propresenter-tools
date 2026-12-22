#!/usr/bin/env python3
"""ProPresenter Tools — Slide Co-Pilot (assist-mode prototype).

Part of ProPresenter Tools (see the README.md at the repository root
— each tool lives in its own folder in this repo).

The co-pilot is a companion for the ProPresenter operator. It listens
to what is being sung, works out where the band actually is, and
suggests the slide to show next. It never advances anything itself:
the operator always confirms. A wrong suggestion costs the operator
a glance; a wrong auto-advance would cost the room a wrong slide.

THIS IS A SIMULATION PROTOTYPE. There is no audio and no ProPresenter
connection. The matcher brain is fed scripted lyric lines (the
`--demo` service below, or the `--selftest` checks) so the matching
logic can be proven before anyone wires it to a microphone. The
roadmap to the real version is in README.md in this folder.

How the matcher works, in brief:

  * Every slide of every song in the library folder is indexed as a
    searchable chunk of normalized tokens (lowercase, punctuation
    stripped).
  * Each word carries a distinctiveness weight: an inverse document
    frequency over the library's slides. Words that appear in many
    slides ("hallelujah", "you", "the") weigh little; words that
    appear in one slide ("faithfulness", "fortress") weigh much.
  * A heard line scores against a slide as the weighted share of the
    slide's words that were heard. A confident match needs the score
    to clear MATCH_THRESHOLD.
  * The co-pilot tracks the current song and slide. A heard line that
    matches the current or next slide is ON TRACK. One that matches a
    different slide of the same song is a JUMP. A line that still
    matches the current song confidently is read within that song;
    only once the current song no longer matches can a line matching
    a different song better than the current song (by a margin) start
    a switch watch — and only a SECOND consecutive line pointing at
    the same other song turns the watch into a SONG SWITCH suggestion,
    so one shared generic line can never trigger a song switch on its
    own. A line that matches nothing confidently is reported
    UNRECOGNIZED rather than guessed at.

Standard library only: any Mac or Windows machine with Python 3.9+
can run it, nothing to install.

Usage:
    python3 slide_copilot.py --demo [--library copilot-library]
        run the scripted service, print the operator display, and
        write copilot-demo-report.md
    python3 slide_copilot.py --selftest
        run the built-in checks

Library format: one .txt file per song in the library folder. A
section label is a short name on its own line, ending in ":" or "]"
("Verse 1:", "Chorus:", "[Bridge]"). Every other non-blank line is a
lyric slide; slides are separated by blank lines. Because a trailing
":" or "]" is what marks a label, lyric lines should not end in those
characters (they would be read as a section name instead). In this
prototype each lyric line is one slide. The song's title comes from
the file name ("you-never-let-me-go.txt" -> "You Never Let Me Go").
"""

import argparse
import math
import os
import re
import sys

# ------------------------------------------------------------------
# Tuning
# ------------------------------------------------------------------

# Weighted share of a slide's words that must be heard before the
# slide counts as matched at all.
MATCH_THRESHOLD = 0.50

# A different song must beat the current song's best score by at
# least this much before a switch watch even starts.
SWITCH_MARGIN = 0.15

# Two other-song slides scoring within this of each other make the
# evidence ambiguous (e.g. the identical generic line in two songs):
# the watch cannot settle on a song, so nothing is suggested.
TIE_EPSILON = 0.05

# Consecutive heard lines that must point at the same other song
# before a song switch is suggested.
SWITCH_LINES_NEEDED = 2

TOKEN_RE = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
LABEL_RE = re.compile(r"^\[?([A-Za-z][A-Za-z0-9 ]*)\]?:?$")


def normalize(text):
    """Lowercase token list for a lyric line."""
    return TOKEN_RE.findall(text.lower().replace("\u2019", "'"))


# ------------------------------------------------------------------
# Library
# ------------------------------------------------------------------

class Slide:
    def __init__(self, song, section, text, index):
        self.song = song          # Song this slide belongs to
        self.section = section    # "Verse 1", "Chorus", ...
        self.text = text          # the lyric line, as written
        self.index = index        # position within the song, 0-based
        self.tokens = set(normalize(text))

    def label(self):
        return "%s — %s, slide %d" % (
            self.song.title, self.section, self.index + 1)


class Song:
    def __init__(self, title):
        self.title = title
        self.slides = []


def parse_song_text(title, text):
    """Parse the plain-text song format into a Song of Slides."""
    song = Song(title)
    section = "Opening"
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        m = LABEL_RE.match(line)
        if m and line.endswith((":", "]")):
            section = m.group(1).strip()
            continue
        song.slides.append(Slide(song, section, line, len(song.slides)))
    return song


def title_from_filename(name):
    base = os.path.splitext(os.path.basename(name))[0]
    return base.replace("-", " ").replace("_", " ").title()


class Library:
    """All songs, indexed: every slide searchable, words weighted."""

    def __init__(self, songs):
        self.songs = songs
        self.slides = [s for song in songs for s in song.slides]
        # Inverse document frequency over slides: a word in many
        # slides is generic and weighs little; a word in one slide
        # is distinctive and weighs much.
        df = {}
        for slide in self.slides:
            for tok in slide.tokens:
                df[tok] = df.get(tok, 0) + 1
        n = max(len(self.slides), 1)
        self.weight = {
            tok: math.log(1.0 + n / count) for tok, count in df.items()
        }

    @classmethod
    def from_texts(cls, texts):
        """texts: {file name: file contents}. Used by folder loading
        and by the selftest, which builds its library in memory."""
        songs = [parse_song_text(title_from_filename(name), text)
                 for name, text in sorted(texts.items())]
        for song in songs:
            if not song.slides:
                sys.stderr.write(
                    "warning: song '%s' has no lyric slides — check "
                    "the file format (a section label ends in ':' or "
                    "']'; every other non-blank line is a lyric "
                    "slide)\n" % song.title)
        return cls(songs)

    @classmethod
    def from_folder(cls, folder):
        texts = {}
        for name in sorted(os.listdir(folder)):
            if name.lower().endswith(".txt"):
                with open(os.path.join(folder, name),
                          encoding="utf-8-sig") as fh:
                    texts[name] = fh.read()
        if not texts:
            raise ValueError("no .txt song files in %s" % folder)
        return cls.from_texts(texts)

    def song(self, title):
        for song in self.songs:
            if song.title == title:
                return song
        raise KeyError(title)

    def score(self, heard_tokens, slide):
        """Weighted share of the slide's words that were heard."""
        total = sum(self.weight.get(t, 0.0) for t in slide.tokens)
        if total <= 0:
            return 0.0
        hit = sum(self.weight.get(t, 0.0)
                  for t in slide.tokens & heard_tokens)
        return hit / total

    def best_in_song(self, heard_tokens, song):
        best, best_score = None, 0.0
        for slide in song.slides:
            s = self.score(heard_tokens, slide)
            if s > best_score:
                best, best_score = slide, s
        return best, best_score

    def best_elsewhere(self, heard_tokens, current_song):
        """Best slide outside the current song, plus whether the
        evidence is ambiguous (another song's slide nearly as good
        — typically the same generic line in two songs)."""
        ranked = []
        for song in self.songs:
            if song is current_song:
                continue
            slide, s = self.best_in_song(heard_tokens, song)
            if slide is not None:
                ranked.append((s, slide))
        if not ranked:
            return None, 0.0, False
        ranked.sort(key=lambda pair: pair[0], reverse=True)
        top_score, top_slide = ranked[0]
        ambiguous = (len(ranked) > 1
                     and top_score - ranked[1][0] <= TIE_EPSILON
                     and ranked[1][1].song is not top_slide.song)
        return top_slide, top_score, ambiguous


# ------------------------------------------------------------------
# The co-pilot
# ------------------------------------------------------------------

class Event:
    """One co-pilot read of one heard line: what the operator
    display shows, and what (if anything) is suggested."""

    def __init__(self, kind, heard, confidence=0.0, slide=None,
                 suggestion=None, note=""):
        self.kind = kind            # ontrack | jump | watch |
                                    # candidate | switch |
                                    # unrecognized
        self.heard = heard
        self.confidence = confidence
        self.slide = slide          # slide the line matched, if any
        self.suggestion = suggestion  # text for the operator display
        self.note = note


class Copilot:
    """Assist mode only. The co-pilot tracks position and suggests;
    it never advances anything itself. A song switch suggestion is
    applied only when the operator confirms it (confirm_switch)."""

    def __init__(self, library, start_song):
        self.library = library
        self.song = start_song
        self.position = -1          # slide index; -1 = not started
        self.pending_song = None    # song a switch watch points at
        self.pending_count = 0

    # -- display helpers -------------------------------------------

    def now_label(self):
        if self.position < 0:
            return "%s — not started" % self.song.title
        return self.song.slides[self.position].label()

    def predicted_next(self):
        """The slide the operator should expect next, on track."""
        nxt = self.position + 1
        if nxt < len(self.song.slides):
            return self.song.slides[nxt]
        return None

    # -- the matcher ------------------------------------------------

    def hear(self, line):
        heard = set(normalize(line))
        cur_slide, cur_score = self.library.best_in_song(heard, self.song)

        if cur_score >= MATCH_THRESHOLD:
            self._clear_pending()
            expected = {self.position, self.position + 1}
            if cur_slide.index in expected:
                self.position = cur_slide.index
                return Event("ontrack", line, cur_score, cur_slide,
                             note="on track")
            old = self.now_label()
            self.position = cur_slide.index
            return Event(
                "jump", line, cur_score, cur_slide,
                suggestion="Jump to %s" % cur_slide.label(),
                note="was at %s" % old)

        other_slide, other_score, ambiguous = self.library.best_elsewhere(
            heard, self.song)

        if (other_slide is not None
                and other_score >= MATCH_THRESHOLD
                and other_score > cur_score + SWITCH_MARGIN):
            if ambiguous:
                self._clear_pending()
                return Event(
                    "watch", line, other_score, other_slide,
                    note="matches more than one other song "
                         "(generic line?) — watching, no suggestion")
            if self.pending_song is other_slide.song:
                self.pending_count += 1
            else:
                self.pending_song = other_slide.song
                self.pending_count = 1
            if self.pending_count >= SWITCH_LINES_NEEDED:
                return Event(
                    "switch", line, other_score, other_slide,
                    suggestion="Open %s" % other_slide.label(),
                    note="%d consecutive lines point at %s"
                         % (self.pending_count,
                            other_slide.song.title))
            return Event(
                "candidate", line, other_score, other_slide,
                note="sounds like %s — one more line to confirm"
                     % other_slide.song.title)

        self._clear_pending()
        return Event("unrecognized", line, max(cur_score, other_score),
                     note="no confident match — holding position")

    def confirm_switch(self, event):
        """The operator pressed the button: open the suggested song
        at the suggested slide. Only a switch suggestion may be
        confirmed — this is the assist-mode safety invariant: the
        co-pilot suggests, the operator confirms, and only a real
        suggestion can be confirmed."""
        if event.kind != "switch":
            raise ValueError(
                "confirm_switch requires a 'switch' event, got '%s'"
                % event.kind)
        self.song = event.slide.song
        self.position = event.slide.index
        self._clear_pending()

    def _clear_pending(self):
        self.pending_song = None
        self.pending_count = 0


# ------------------------------------------------------------------
# Demo: a scripted service
# ------------------------------------------------------------------
#
# Each feed entry: the heard line, where the band truly is (song
# title + the exact lyric line), the beat the co-pilot is expected to
# read, and a note for the report. The harness plays the operator: a
# song switch suggestion is confirmed only when it names the song the
# band truly switched to (a wrong suggestion would be rejected, cost
# a glance, and count as a false alarm).

A = "Morning Light Has Come"
C = "You Never Let Me Go"

DEMO_FEED = [
    # Song A in order — next-slide predictions land.
    dict(line="The morning light has come again", song=A,
         expect="ontrack", beat="Song A opens; predictions begin"),
    dict(line="And mercy wakes the sleeping land", song=A,
         expect="ontrack", beat="on track"),
    dict(line="You lift my eyes to see the dawn", song=A,
         expect="ontrack", beat="on track"),
    dict(line="And put a new song in my hands", song=A,
         expect="ontrack", beat="on track"),
    dict(line="Hallelujah, hallelujah", song=A,
         expect="ontrack",
         beat="the generic line — it is also in Song B, but the "
              "band is in Song A and the co-pilot stays in Song A"),
    dict(line="Great is Your faithfulness to me", song=A,
         expect="ontrack", beat="on track"),
    # The band skips the rest of the chorus and all of Verse 2,
    # straight to the Bridge.
    dict(line="Let the river run through the desert land", song=A,
         expect="jump", beat="JUMP: band skips the rest of the "
                             "Chorus and all of Verse 2, straight "
                             "to the Bridge"),
    dict(line="Till the dry ground blooms again", song=A,
         expect="ontrack", beat="on track after the jump"),
    # ...and returns to the Chorus.
    dict(line="Hallelujah, hallelujah", song=A,
         expect="jump", beat="RETURN: back to the Chorus"),
    dict(line="Great is Your faithfulness to me", song=A,
         expect="ontrack", beat="on track"),
    dict(line="Morning by morning I will sing", song=A,
         expect="ontrack", beat="on track"),
    # Without warning, the band switches to Song C's chorus — a song
    # that was never in the playlist.
    dict(line="You never let me go, You never let me go", song=C,
         expect="candidate",
         beat="SWITCH begins: first line of Song C's chorus — "
              "watch only, no suggestion yet"),
    dict(line="Through the fire and through the flood", song=C,
         expect="switch",
         beat="SWITCH confirmed by a second line: suggest opening "
              "Song C at the Chorus"),
    dict(line="You hold me fast, You hold me fast", song=C,
         expect="ontrack", beat="on track in Song C"),
    dict(line="By the power of Your blood", song=C,
         expect="ontrack", beat="on track in Song C"),
    # A spontaneous ad-lib that is in no song.
    dict(line="Oh yeah, sing it out church, make some noise tonight",
         song=None, expect="unrecognized",
         beat="AD-LIB: in no song — co-pilot says so, holds position"),
    # The band returns to Song A's final chorus. The generic first
    # line is shared with Song B, so the co-pilot can only watch;
    # the distinctive second line settles it.
    dict(line="Hallelujah, hallelujah", song=A,
         expect="watch",
         beat="RETURN begins: generic line matches Songs A and B "
              "equally — watch only, no suggestion"),
    dict(line="Great is Your faithfulness to me", song=A,
         expect="candidate",
         beat="distinctive line: Song A candidate, one more to "
              "confirm"),
    dict(line="Morning by morning I will sing", song=A,
         expect="switch",
         beat="SWITCH back to Song A at the Chorus"),
    dict(line="Of all that You have promised me", song=A,
         expect="ontrack", beat="final chorus, on track to the end"),
]


def run_demo(library):
    """Play the scripted service. Returns (rows, stats) where each
    row is a dict for the report timeline."""
    copilot = Copilot(library, library.song(A))
    rows = []
    stats = dict(lines=0, correct=0, jumps=0, switches=0,
                 switches_confirmed=0, false_alarms=0, unrecognized=0)
    for entry in DEMO_FEED:
        stats["lines"] += 1
        event = copilot.hear(entry["line"])
        correct = event.kind == entry["expect"]
        action = ""
        if event.kind == "switch":
            stats["switches"] += 1
            if event.slide.song.title == entry["song"]:
                copilot.confirm_switch(event)
                stats["switches_confirmed"] += 1
                action = "operator confirms: song opened"
            else:
                stats["false_alarms"] += 1
                correct = False
                action = "operator rejects: wrong song"
        if event.kind == "jump":
            stats["jumps"] += 1
            if event.slide.song.title != entry["song"]:
                stats["false_alarms"] += 1
                correct = False
        if event.kind == "candidate" and entry["song"] is not None:
            # A candidate must name the song the band is really
            # heading to; one pointing at the wrong song is a false
            # alarm, not a correct read. (A "watch" is only produced
            # when the evidence is genuinely ambiguous between songs,
            # so the kind check above already asserts the ambiguity;
            # there is no single correct song for a watch to name.)
            if event.slide.song.title != entry["song"]:
                stats["false_alarms"] += 1
                correct = False
                action = "candidate names the wrong song"
        if event.kind == "unrecognized":
            stats["unrecognized"] += 1
        if correct:
            stats["correct"] += 1
        nxt = copilot.predicted_next()
        rows.append(dict(
            n=stats["lines"], line=entry["line"], beat=entry["beat"],
            kind=event.kind, confidence=event.confidence,
            suggestion=event.suggestion or event.note,
            now=copilot.now_label(),
            next=nxt.label() if nxt else "(end of song)",
            action=action, correct=correct))
    return rows, stats


KIND_LABEL = {
    "ontrack": "On track",
    "jump": "Jump detected",
    "watch": "Watching (ambiguous)",
    "candidate": "Switch candidate",
    "switch": "SONG SWITCH suggested",
    "unrecognized": "Unrecognized",
}


def print_demo(rows, stats):
    print("=" * 72)
    print("SLIDE CO-PILOT — OPERATOR DISPLAY (simulated service)")
    print("=" * 72)
    for row in rows:
        print("\n♪ heard: %s" % row["line"])
        print("  read:       %s (confidence %.2f)"
              % (KIND_LABEL[row["kind"]], row["confidence"]))
        if row["suggestion"]:
            print("  display:    %s" % row["suggestion"])
        if row["action"]:
            print("  operator:   %s" % row["action"])
        print("  now:        %s" % row["now"])
        print("  predicted:  next is %s" % row["next"])
        print("  verdict:    %s" % ("correct" if row["correct"]
                                    else "MISREAD"))
    print("\n" + "-" * 72)
    print("Summary: %d lines, %d read correctly, %d jumps caught, "
          "%d song switches suggested, %d false alarms, "
          "%d unrecognized lines held."
          % (stats["lines"], stats["correct"], stats["jumps"],
             stats["switches"], stats["false_alarms"],
             stats["unrecognized"]))


def write_demo_report(rows, stats, path):
    out = []
    out.append("# Slide Co-Pilot — demo report")
    out.append("")
    out.append("Simulated service run of `slide_copilot.py --demo` "
               "against the sample library in `copilot-library/`. "
               "No audio, no ProPresenter: a scripted lyric feed "
               "stands in for the band. The harness plays the "
               "operator — a song switch suggestion is confirmed "
               "only when it names the song the band truly switched "
               "to.")
    out.append("")
    out.append("## Timeline")
    out.append("")
    out.append("| # | Heard line | Co-pilot read | Suggestion / note "
               "| Now showing | Correct? |")
    out.append("|---|------------|---------------|-------------------"
               "|---------------|----------|")
    for row in rows:
        out.append("| %d | %s | %s (%.2f) | %s | %s | %s |" % (
            row["n"], row["line"], KIND_LABEL[row["kind"]],
            row["confidence"], row["suggestion"], row["now"],
            "yes" if row["correct"] else "**NO**"))
    out.append("")
    out.append("## The beats")
    out.append("")
    for row in rows:
        out.append("- Line %d — %s" % (row["n"], row["beat"]))
    out.append("")
    out.append("## Summary")
    out.append("")
    out.append("- Heard lines: %d" % stats["lines"])
    out.append("- Read correctly: %d" % stats["correct"])
    out.append("- Jumps within a song caught: %d" % stats["jumps"])
    switches = stats["switches"]
    confirmed = stats.get("switches_confirmed", switches)
    rejected = switches - confirmed
    if rejected == 0:
        out.append("- Song switch suggestions: %d (all confirmed by "
                   "the operator)" % switches)
    else:
        out.append("- Song switch suggestions: %d (%d confirmed, "
                   "%d rejected by the operator)"
                   % (switches, confirmed, rejected))
    out.append("- False alarms: %d" % stats["false_alarms"])
    out.append("- Unrecognized lines held without guessing: %d"
               % stats["unrecognized"])
    out.append("")
    out.append("Assist mode throughout: the co-pilot suggested, the "
               "operator confirmed. Nothing advanced on its own.")
    out.append("")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out))


# ------------------------------------------------------------------
# Selftest
# ------------------------------------------------------------------

def _selftest_library():
    """Build the selftest library from the demo library folder when
    it is present (it ships with the prototype); the checks run
    against the same songs the demo uses."""
    folder = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "copilot-library")
    return Library.from_folder(folder)


def run_selftest():
    checks = []

    def check(name, ok):
        checks.append((name, ok))
        print("  [%s] %s" % ("PASS" if ok else "FAIL", name))

    lib = _selftest_library()
    song_a = lib.song(A)
    song_c = lib.song(C)
    song_d = lib.song("Quiet Waters")

    # 1. Ordered prediction: Song A straight through, every line
    #    read as on-track and the position advancing.
    cp = Copilot(lib, song_a)
    ok = True
    for slide in song_a.slides[:6]:
        ev = cp.hear(slide.text)
        ok = ok and ev.kind == "ontrack" and cp.position == slide.index
    check("ordered lines read as on-track, position advancing", ok)
    nxt = cp.predicted_next()
    check("next slide predicted after each line",
          nxt is not None and nxt.index == 6)

    # 2. Within-song jump: Verse 1 straight to the Bridge.
    cp = Copilot(lib, song_a)
    cp.hear(song_a.slides[0].text)
    ev = cp.hear("Let the river run through the desert land")
    check("jump Verse 1 -> Bridge detected and named",
          ev.kind == "jump" and ev.slide.section == "Bridge"
          and cp.position == ev.slide.index)

    # 3. Cross-song recognition: two lines of Song C's chorus while
    #    sitting in Song A produce a switch suggestion naming C and
    #    the Chorus; one line alone does not.
    cp = Copilot(lib, song_a)
    cp.hear(song_a.slides[0].text)
    ev1 = cp.hear("You never let me go, You never let me go")
    ev2 = cp.hear("Through the fire and through the flood")
    check("first line of another song is only a candidate",
          ev1.kind == "candidate")
    check("second line triggers a switch suggestion naming the "
          "song and section",
          ev2.kind == "switch" and ev2.slide.song is song_c
          and ev2.slide.section == "Chorus")
    cp.confirm_switch(ev2)
    check("confirming opens the new song at the matched slide",
          cp.song is song_c and cp.position == ev2.slide.index)

    # 4a. Generic-line resistance: the shared "Hallelujah" line,
    #     heard while in Song D (which has no such line), is
    #     ambiguous between Songs A and B — no switch, no candidate.
    cp = Copilot(lib, song_d)
    cp.hear(song_d.slides[0].text)
    ev = cp.hear("Hallelujah, hallelujah")
    check("one shared generic line triggers no song switch",
          ev.kind == "watch" and cp.song is song_d)

    # 4b. ...and while in Song A it simply matches Song A's own
    #     chorus slide instead of suggesting Song B.
    cp = Copilot(lib, song_a)
    for slide in song_a.slides[:4]:
        cp.hear(slide.text)
    ev = cp.hear("Hallelujah, hallelujah")
    check("generic line inside its own song stays in that song",
          ev.kind == "ontrack" and cp.song is song_a)

    # 4c. One distinctive line of another song, followed by a line
    #     of the current song, never becomes a switch (2-line rule).
    cp = Copilot(lib, song_a)
    cp.hear(song_a.slides[0].text)
    cp.hear("You never let me go, You never let me go")
    ev = cp.hear(song_a.slides[1].text)
    check("single stray line from another song is forgotten",
          ev.kind == "ontrack" and cp.song is song_a)

    # 5. Unrecognized input: no match, position held, no guessing.
    cp = Copilot(lib, song_a)
    cp.hear(song_a.slides[0].text)
    before = cp.position
    ev = cp.hear("Oh yeah, sing it out church, make some noise "
                 "tonight")
    check("ad-lib line reported unrecognized, position held",
          ev.kind == "unrecognized" and cp.position == before)

    failed = [name for name, ok in checks if not ok]
    print("\n%d/%d checks passed" % (len(checks) - len(failed),
                                     len(checks)))
    return 1 if failed else 0


# ------------------------------------------------------------------
# Main
# ------------------------------------------------------------------

def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Slide Co-Pilot prototype (assist mode, "
                    "simulated feed).")
    parser.add_argument("--demo", action="store_true",
                        help="run the scripted service and write "
                             "copilot-demo-report.md")
    parser.add_argument("--selftest", action="store_true",
                        help="run the built-in checks")
    parser.add_argument("--library", default=None,
                        help="library folder (default: "
                             "copilot-library next to this script)")
    parser.add_argument("--report", default=None,
                        help="demo report path (default: "
                             "copilot-demo-report.md next to this "
                             "script)")
    args = parser.parse_args(argv)

    # Keep the operator display printable even on a console whose
    # encoding cannot represent every glyph (e.g. Windows with output
    # redirected to a file, which falls back to the ANSI code page):
    # replace un-encodable characters instead of crashing. On a UTF-8
    # terminal this is a no-op and the glyphs are unchanged.
    try:
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass

    here = os.path.dirname(os.path.abspath(__file__))
    if args.selftest:
        if args.library is not None:
            sys.stderr.write(
                "error: --library cannot be combined with --selftest; "
                "the built-in checks run against the bundled "
                "copilot-library\n")
            return 2
        return run_selftest()
    if args.demo:
        lib_path = args.library or os.path.join(here, "copilot-library")
        try:
            library = Library.from_folder(lib_path)
        except OSError as exc:
            sys.stderr.write(
                "error: cannot read library folder '%s': %s\n"
                % (lib_path, exc))
            return 2
        except ValueError as exc:
            sys.stderr.write("error: %s\n" % exc)
            return 2
        try:
            library.song(A)
        except KeyError:
            sys.stderr.write(
                "error: the demo needs the song '%s' in the library; "
                "found: %s\n"
                % (A, ", ".join(sorted(s.title for s in library.songs))))
            return 2
        rows, stats = run_demo(library)
        print_demo(rows, stats)
        report = args.report or os.path.join(
            here, "copilot-demo-report.md")
        write_demo_report(rows, stats, report)
        print("\nReport written to %s" % report)
        return 0 if stats["correct"] == stats["lines"] else 1
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
