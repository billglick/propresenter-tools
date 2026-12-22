# Now Playing Bridge — context for Claude

Part of **ProPresenter Tools**. Project-wide context is in `CLAUDE.md` on
`main`; planning is in `PLANNING.md` on `main`. The repo is the project's
source of truth — pull `main` and the `dev/*` branches before working.

## What it does

At church, music plays from Spotify before and after services, usually from
an iPad or another computer — not necessarily the ProPresenter machine.
This bridge runs on the ProPresenter computer, polls Spotify's
currently-playing feed every 5 seconds, and pushes the track's title and
artist into a ProPresenter Message's {Title}/{Artist} tokens via the
network API, so the current song shows over the announcement-slide loop.
It shows the message on a song change and hides it about 10 seconds after
playback stops or pauses.

## Key facts

- `now_playing_bridge.py`, Python 3.9+, standard library only.
- Modes: `--setup` (one-time Spotify sign-in through a free developer app;
  the refresh token is saved locally), `--test` (shows a sample song for 5
  seconds). Config comes from a local `config.json` copied from
  `config.example.json`; credentials never go in version control.
- Requires ProPresenter's network API (7.9+).

## State and caveats

- Prototype built 2026-12-14; syntax-checked only. **Not yet tested
  against the church's Spotify account or ProPresenter machine.**
- The bridge shows whatever the signed-in Spotify account plays anywhere.
  A dedicated booth account is strongly preferred over a personal account
  also used at home.
- Pending setup (church side): the Spotify developer app, the network API
  enabled with its port noted, and the "Now Playing" Message created with
  the two tokens. Checklist in `PLANNING.md` on `main`.
- Recognition fallback (ShazamKit / ACRCloud off a board feed) is an idea
  on hold, not built — see `PLANNING.md`. Apple Music has no
  currently-playing API.
