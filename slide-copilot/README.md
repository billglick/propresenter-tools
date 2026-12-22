# Slide Co-Pilot — assist-mode prototype

A companion for the ProPresenter operator. The co-pilot listens to
what is being sung, works out where the band actually is, and
suggests the slide to show next — including catching the moment the
band jumps to a different part of the song, or spontaneously switches
to the chorus of a song that was never in the playlist.

**This prototype is a simulation.** There is no audio and no
ProPresenter connection yet. A scripted lyric feed stands in for the
band so the matching brain can be proven first. What is proven here
is the part that has to be right: given the words being sung, does
the co-pilot know where the band is, and does it suggest the right
thing?

## Run it

From the repository root (or from this folder — both work):

```
python3 slide-copilot/slide_copilot.py --demo      # the scripted service
python3 slide-copilot/slide_copilot.py --selftest  # the built-in checks
```

The test suite lives here too — run it from this folder:

```
python3 -m unittest discover -v
```

`--demo` prints the operator display as the service unfolds and
writes `copilot-demo-report.md`: a timeline of every heard line, the
co-pilot's read, its suggestion, and whether it was right. The demo
library in `copilot-library/` holds four short sample songs written
for this prototype (one line per slide). Song files are plain text:
a section label on its own line (ending in ":" or "]"), then one
lyric line per slide; the title comes from the file name. A lyric
line should not itself end in ":" or "]" — those characters mark a
section label.

The demo service, in order: Song A plays straight (predictions
land), the band **skips from the Chorus to the Bridge** (jump
caught), **returns to the Chorus** (caught), then **switches without
warning to Song C's chorus** — a song not in the playlist (library
recognition, suggested after two lines), an **ad-lib line** is
reported unrecognized rather than guessed at, and the band **returns
to Song A**, where the shared generic first line only starts a watch
and the distinctive second line confirms the switch back.
Result: 20 lines, 20 read correctly, 0 false alarms.

## How the matcher works

- **Index.** Every slide of every song in the library is a
  searchable chunk of normalized tokens (lowercase, punctuation
  stripped). In a real library this index is built once from the
  church's actual song collection.
- **Distinctiveness weighting.** Each word is weighted by inverse
  document frequency across all slides in the library. A word that
  appears in many slides — "hallelujah", "you", "the" — weighs
  almost nothing. A word that appears in one slide — "faithfulness",
  "fortress" — weighs a lot. This is what keeps generic lines from
  impersonating a song: a shared "Hallelujah, hallelujah" line
  matches its own slide perfectly but carries almost no evidence
  about *which song* it came from.
- **Scoring.** A heard line scores against a slide as the weighted
  share of the slide's words that were heard. A match needs the
  score to clear 0.50 (`MATCH_THRESHOLD`).
- **On track / next-slide prediction.** The co-pilot tracks the
  current song and slide. A line matching the current or next slide
  confirms the position, and the display always shows the predicted
  next slide so the operator is one step ahead.
- **Jump detection.** A line matching a *different* slide of the
  same song — the band skipped Verse 2, repeated the chorus, went
  straight to the bridge — is reported as a jump to that slide,
  named by section.
- **Library recognition (song switches).** The current song has
  priority: a line that still matches it confidently is read within
  that song, as on-track or a jump. Only once the current song no
  longer matches can a line matching a different song better than the
  current song (by a margin) start a **watch**. Only a **second
  consecutive line** pointing at the same other song becomes a
  suggestion: "Open *Song* — *Section*, slide
  *N*." One line is never enough — not a distinctive line, and
  certainly not a generic one. If two songs match equally well (the
  identical generic line in both), the evidence is ambiguous and the
  co-pilot just watches.
- **Unrecognized.** A line that matches nothing confidently is
  reported as unrecognized and the position is held. The co-pilot
  says "I don't know" instead of guessing — ad-libs, spoken
  interludes, and songs missing from the library all land here.

## Assist mode, on purpose

The co-pilot **suggests; the operator confirms**. It never advances
a slide on its own. That is a deliberate design stance, not a
missing feature:

- A wrong suggestion costs the operator a glance. A wrong
  auto-advance puts the wrong words in front of the whole room.
- Trust is earned in the booth: run it in assist mode for a few
  Sundays, watch it be right, then talk about automation.
- The operator stays an operator — listening to the room and the
  Spirit — instead of becoming a supervisor of a robot.

## What the operator display shows

For every line heard, one glanceable block:

```
♪ heard: Through the fire and through the flood
  read:       SONG SWITCH suggested (confidence 1.00)
  display:    Open You Never Let Me Go — Chorus, slide 6
  now:        Morning Light Has Come — Chorus, slide 7
  predicted:  next is Morning Light Has Come — Chorus, slide 8
```

`now` is where the co-pilot believes the band is; `predicted` is the
slide it expects next; `display` carries the suggestion when there
is one. In the real version this becomes a small booth window with
one confirm button (and the previous song one click back, for when
the band returns).

## Honest limits of the prototype

- **Perfect input.** The simulated feed delivers exact lyric lines.
  Real speech-to-text delivers fragments, mishearings, and lag; the
  matcher will need to score partial lines and tolerate errors. The
  thresholds here will need re-tuning against real transcripts.
- **One line per slide.** Real presentations put several lines on a
  slide; the index unit becomes the slide's full text, which the
  scoring already handles (it is a share of the slide's words), but
  the demo does not prove it.
- **Tiny library.** Four songs. Distinctiveness weighting gets
  *better* with a real library (more contrast), but rare-word
  collisions across hundreds of songs will happen; the 2-line rule
  and the margin are the guardrails, and they will need field time.
- **No timing model.** The prototype reacts line by line; it does
  not yet use *when* lines arrive (a long pause, a repeated vamp) as
  evidence.
- **First occurrence wins.** A heard line is matched to the *first*
  slide it fits. If a song repeats an identical line on several
  slides (a chorus written out twice), a repeat reads as the first
  pass, and the slide numbers after it point at the first copy.
  Position-aware tie-breaking lands with the real-library milestone.

## Roadmap to the real version

1. **Audio in.** A clean board or vocal feed — not a room mic —
   into the ProPresenter computer (or a booth laptop).
2. **Transcription.** A local speech-to-text engine (Whisper-class,
   running on the booth machine, no cloud) turning the feed into a
   stream of lyric fragments with timestamps.
3. **This matcher, unchanged in spirit.** Fragments feed the same
   index/score/state logic; the library index is built from the
   church's real ProPresenter library instead of text files.
4. **ProPresenter API.** The co-pilot reads the currently active
   presentation to seed its position, shows its suggestions in a
   booth window, and — only when the operator confirms — triggers
   the suggested slide or presentation through the network API
   (ProPresenter 7.9+), the same API the other tools in this repo
   use.
5. **Auto-advance stays opt-in and unbuilt.** If it ever ships, it
   ships per-song, at high confidence only, never mid-last-line,
   and it yields instantly to any manual click.
