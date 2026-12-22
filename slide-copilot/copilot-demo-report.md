# Slide Co-Pilot — demo report

Simulated service run of `slide_copilot.py --demo` against the sample library in `copilot-library/`. No audio, no ProPresenter: a scripted lyric feed stands in for the band. The harness plays the operator — a song switch suggestion is confirmed only when it names the song the band truly switched to.

## Timeline

| # | Heard line | Co-pilot read | Suggestion / note | Now showing | Correct? |
|---|------------|---------------|-------------------|---------------|----------|
| 1 | The morning light has come again | On track (1.00) | on track | Morning Light Has Come — Verse 1, slide 1 | yes |
| 2 | And mercy wakes the sleeping land | On track (1.00) | on track | Morning Light Has Come — Verse 1, slide 2 | yes |
| 3 | You lift my eyes to see the dawn | On track (1.00) | on track | Morning Light Has Come — Verse 1, slide 3 | yes |
| 4 | And put a new song in my hands | On track (1.00) | on track | Morning Light Has Come — Verse 1, slide 4 | yes |
| 5 | Hallelujah, hallelujah | On track (1.00) | on track | Morning Light Has Come — Chorus, slide 5 | yes |
| 6 | Great is Your faithfulness to me | On track (1.00) | on track | Morning Light Has Come — Chorus, slide 6 | yes |
| 7 | Let the river run through the desert land | Jump detected (1.00) | Jump to Morning Light Has Come — Bridge, slide 13 | Morning Light Has Come — Bridge, slide 13 | yes |
| 8 | Till the dry ground blooms again | On track (1.00) | on track | Morning Light Has Come — Bridge, slide 14 | yes |
| 9 | Hallelujah, hallelujah | Jump detected (1.00) | Jump to Morning Light Has Come — Chorus, slide 5 | Morning Light Has Come — Chorus, slide 5 | yes |
| 10 | Great is Your faithfulness to me | On track (1.00) | on track | Morning Light Has Come — Chorus, slide 6 | yes |
| 11 | Morning by morning I will sing | On track (1.00) | on track | Morning Light Has Come — Chorus, slide 7 | yes |
| 12 | You never let me go, You never let me go | Switch candidate (1.00) | sounds like You Never Let Me Go — one more line to confirm | Morning Light Has Come — Chorus, slide 7 | yes |
| 13 | Through the fire and through the flood | SONG SWITCH suggested (1.00) | Open You Never Let Me Go — Chorus, slide 6 | You Never Let Me Go — Chorus, slide 6 | yes |
| 14 | You hold me fast, You hold me fast | On track (1.00) | on track | You Never Let Me Go — Chorus, slide 7 | yes |
| 15 | By the power of Your blood | On track (1.00) | on track | You Never Let Me Go — Chorus, slide 8 | yes |
| 16 | Oh yeah, sing it out church, make some noise tonight | Unrecognized (0.24) | no confident match — holding position | You Never Let Me Go — Chorus, slide 8 | yes |
| 17 | Hallelujah, hallelujah | Watching (ambiguous) (1.00) | matches more than one other song (generic line?) — watching, no suggestion | You Never Let Me Go — Chorus, slide 8 | yes |
| 18 | Great is Your faithfulness to me | Switch candidate (1.00) | sounds like Morning Light Has Come — one more line to confirm | You Never Let Me Go — Chorus, slide 8 | yes |
| 19 | Morning by morning I will sing | SONG SWITCH suggested (1.00) | Open Morning Light Has Come — Chorus, slide 7 | Morning Light Has Come — Chorus, slide 7 | yes |
| 20 | Of all that You have promised me | On track (1.00) | on track | Morning Light Has Come — Chorus, slide 8 | yes |

## The beats

- Line 1 — Song A opens; predictions begin
- Line 2 — on track
- Line 3 — on track
- Line 4 — on track
- Line 5 — the generic line — it is also in Song B, but the band is in Song A and the co-pilot stays in Song A
- Line 6 — on track
- Line 7 — JUMP: band skips the rest of the Chorus and all of Verse 2, straight to the Bridge
- Line 8 — on track after the jump
- Line 9 — RETURN: back to the Chorus
- Line 10 — on track
- Line 11 — on track
- Line 12 — SWITCH begins: first line of Song C's chorus — watch only, no suggestion yet
- Line 13 — SWITCH confirmed by a second line: suggest opening Song C at the Chorus
- Line 14 — on track in Song C
- Line 15 — on track in Song C
- Line 16 — AD-LIB: in no song — co-pilot says so, holds position
- Line 17 — RETURN begins: generic line matches Songs A and B equally — watch only, no suggestion
- Line 18 — distinctive line: Song A candidate, one more to confirm
- Line 19 — SWITCH back to Song A at the Chorus
- Line 20 — final chorus, on track to the end

## Summary

- Heard lines: 20
- Read correctly: 20
- Jumps within a song caught: 2
- Song switch suggestions: 2 (all confirmed by the operator)
- False alarms: 0
- Unrecognized lines held without guessing: 1

Assist mode throughout: the co-pilot suggested, the operator confirmed. Nothing advanced on its own.
