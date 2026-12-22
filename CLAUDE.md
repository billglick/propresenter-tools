# Pronoun Converter — context for Claude

Part of **ProPresenter Tools**. Project-wide context is in `CLAUDE.md` on
`main`; planning is in `PLANNING.md` on `main`. The repo is the project's
source of truth — pull `main` and the `dev/*` branches before working.

## What it is

Bill's idea (2026-12-20): he has often wished ProPresenter could change the
pronouns/tense of address in lyrics live — "He is good" sung as "You are
good." ProPresenter has no plugin SDK and its API offers no supported way
to rewrite the live slide mid-song, so the workable form is this converter:
plain-text lyrics in, a converted second-person "You" version out, plus a
side-by-side review report, so a human-checked "You" version can be
imported as a second arrangement of the song. The converter never talks to
ProPresenter.

## Key facts

- `pronoun_converter.py`, Python 3, standard library only. Self-test:
  `python3 pronoun_converter.py --selftest` — 31/31 checks pass.
- Conversions: He→You, Him→You, His→Your/Yours, Himself→Yourself, with
  verb agreement handled ("He reigns" → "You reign").
- It flags lines it will not guess at (quoted speech, contractions, mixed
  address, possible human referents) instead of silently converting them.
- On the sample song shipped here: 19 lines — 15 converted, 3 flagged, 1
  unchanged. See `sample-song-review.md`.

## State

- Prototype built 2026-12-20; it lived as a local-only tool until Bill
  asked for it to have its own branch on 2026-12-22.
- Awaiting Bill's review of the sample conversion and his judgment of the
  rules against real songs. Output always needs a human review pass before
  a converted version is used in a service.
