# ProPresenter Tools — project context for Claude

**This repository is the single source of truth for the ProPresenter Tools
project** (Bill's instruction, 2026-12-22). All project documentation, context,
and planning live here, in this repo, on the branch they belong to. Older
copies elsewhere (local notes, Google Drive) are archives and may be stale.

**Before doing any work on this project, pull `main` and every `dev/*`
branch and read the `CLAUDE.md` on `main` plus the `CLAUDE.md` on the branch
you are working in.** Bill updates code in these branches himself; never rely
on a remembered or local copy of a file when the repo has it.

## What this project is

A collection of small utilities that connect other systems to
[ProPresenter](https://renewedvision.com/propresenter/) for live church
production at The Vineyard Church of Central Illinois (Urbana), where Bill
volunteers on the production crew. ProPresenter has no plugin SDK, so every
tool lives outside the app and drives it through ProPresenter's official
network API (7.9+; docs at renewedvision.com/propresenter/api).

Design stance across all tools: small, single-purpose, conservative. Tools
suggest or display; a human operator stays in control of what reaches the
screen. All prototypes are Python 3, standard library only, and credentials
and real configs stay out of version control (see `.gitignore` on the
branches).

## Branch map

- `main` — umbrella README plus this file and `PLANNING.md`. Tools merge here
  when they are ready to use.
- `dev/now-playing-bridge` — Now Playing Bridge: polls the booth Spotify
  account's currently-playing track and fills a ProPresenter Message's
  {Title}/{Artist} tokens for the pre/post-service announcement loop.
- `dev/parent-call-bridge` — Parent Call Bridge: a parent or children's
  worker texts a pickup code to a number; the bridge shows it in a
  ProPresenter Message for two minutes.
- `dev/slide-copilot` — Slide Co-Pilot: listens to what is actually being
  sung or said, matches it against the slide library, and suggests the next
  slide, catches unplanned jumps, and recognizes songs started outside the
  playlist. Assist mode first.
- `dev/pronoun-converter` — Pronoun Converter: converts a song's lyrics from
  third person ("He is good") to second person ("You are good") with verb
  agreement, producing a reviewed "You" version as a second arrangement.
  Does not talk to ProPresenter.

Each `dev/*` branch carries that tool's code in its own folder
(`slide-copilot/`, `now-playing-bridge/`, `parent-call-bridge/`,
`pronoun-converter/`): the tool's `README.md`, its script, its config
example and sample files, its tests, and its `CLAUDE.md` with the tool's
design decisions, current state, and next steps — read it before touching
that tool. The repository root holds the umbrella `README.md`, this file,
`PLANNING.md`, and `.gitignore`; each tool's CI lives in
`.github/workflows/<tool>.yml`, scoped to that tool's folder.

## Status snapshot (2026-12-22)

All four tools exist as working prototypes, each self-tested against mocks
or scripted input. **None has been tested against the church's actual
ProPresenter install or accounts yet** — that is the main open work; see
`PLANNING.md` for the per-tool setup checklists and open decisions.

Bill began updating the code in these branches himself on 2026-12-22; the
repo, not any assistant's notes, is where current state lives.

## History in brief

- Started 2026-12-14 as "SongProp," a now-playing overlay only.
- Renamed to **ProPresenter Tools** on 2026-12-20 when the project grew past
  one tool.
- Repo created 2026-12-21 under Bill's own GitHub account (not an
  organization), README-only `main` plus seeded dev branches. The Pronoun
  Converter got its branch on 2026-12-22.
- Direction note: Bill is interested in tools that integrate ProPresenter
  with other apps and systems. A long brainstorm list of integration ideas
  was presented on 2026-12-20 and did not resonate with him — do not
  re-pitch it. The pronoun converter and slide co-pilot were his own ideas
  and are the direction he chose.
