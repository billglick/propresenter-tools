# Slide Co-Pilot — context for Claude

Part of **ProPresenter Tools**. Project-wide context is in `CLAUDE.md` on
`main`; planning is in `PLANNING.md` on `main`. The repo is the project's
source of truth — pull `main` and the `dev/*` branches before working.

## What it is

Bill's idea (2026-12-20): a live-listening assistant for the ProPresenter
operator. It listens to a board/vocal feed, transcribes near-real-time, and
matches what is sung or said against the slide text to:

- anticipate the next slide in songs and sermons;
- match against **every** slide in a song, so a band jump (verse 2 straight
  to the bridge, an unplanned chorus repeat) is detected and pointed to;
- recognize a song the band starts that is **not in the playlist** — the
  church's whole song library is pre-indexed at slide level, and the
  co-pilot surfaces a one-click "open this song at this slide" card, with
  the current song one click back.

**Assist mode first** is the standing design stance: the co-pilot suggests,
the operator confirms and advances. Auto-advance is a possible later step
with guardrails (high confidence only, never mid-last-line, instant manual
override).

## The prototype

- `slide_copilot.py`, Python 3, standard library only — a **simulation**:
  a scripted lyric feed, no audio, no ProPresenter connection yet.
- The matcher uses IDF distinctiveness weighting (generic lines like
  "hallelujah" carry little weight), a weighted-share score (threshold
  0.50), a switch margin of 0.15, and a 2-consecutive-line rule before
  suggesting a song switch.
- Self-test passes 10/10. The demo (`copilot-demo-report.md`) ran 20 lines:
  2 jumps caught, 2 song-switch suggestions confirmed, 0 false alarms, 1
  ad-lib correctly held as unrecognized. `copilot-library/` holds the 4
  original demo songs.

## Honest limits and next step

- Sung-lyrics transcription accuracy is the unproven part. The ears are
  the next build: Apple Speech framework on-device (free; preferred first
  on a Mac booth machine, via a small Swift helper) or local Whisper
  (open-source, free — only hosted APIs cost money).
- Shazam-style fingerprinting does **not** help here: it identifies
  recordings, not live performances.
- Needs a clean board/vocal feed, not a room mic; expect about a second of
  listening lag; ad-libs can fool it. First real test: assist mode on a
  Sunday.
