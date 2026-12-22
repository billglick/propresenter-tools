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
- Modes: `--setup-message` (one-time: creates the Now Playing Message in
  ProPresenter via the network API — needs only `propresenter_port` in
  config.json, picks the theme via the optional `message_theme` key, and
  is a no-op if the Message already exists), `--setup` (one-time Spotify
  sign-in through a free developer app; the refresh token is saved
  locally), `--test` (shows a sample song for 5 seconds; needs
  ProPresenter but not Spotify). Config comes from a local `config.json`
  copied from `config.example.json` (multi-line and commented: whole-line
  `#` comments are allowed and stripped before parsing, a UTF-8 BOM is
  tolerated, and malformed JSON exits with a clean message); credentials
  never go in version control. Required config keys are validated per
  mode, and bad numeric values (`poll_seconds`/`hide_after_polls`) exit
  with a clean message.
- Requires ProPresenter's network API (7.9+).
- Tests: `test_now_playing_bridge.py` (stdlib unittest, no network, no
  Spotify) using `fake_propresenter.py`, an importable FakeProPresenter
  test double that mirrors the client's interface and records calls.
  CI runs py_compile, the missing-config smoke test, and the unit tests.

## State and caveats

- Prototype built 2026-12-14; reviewed, fixed, and unit-tested 2026-12-22
  (three-pass review with adjudication; fixes include the Ctrl+C
  hide-on-exit bug, the revoked-token clean exit, startup and setup
  tracebacks turned into clean messages, bounded 401/429 retries, atomic
  token writes, unknown-argument rejection, per-mode config validation,
  and the `--setup-message` mode). **Still not tested against the
  church's Spotify account or ProPresenter machine** — `--setup-message`
  follows the documented API schema (openapi.propresenter.com) but has
  only run against a mock ProPresenter so far.
- The bridge shows whatever the signed-in Spotify account plays anywhere.
  A dedicated booth account is strongly preferred over a personal account
  also used at home.
- Pending setup (church side): the Spotify developer app, the network API
  enabled with its port noted, and the "Now Playing" Message created with
  the two tokens (`--setup-message` creates it). Checklist in
  `PLANNING.md` on `main`.
- Recognition fallback: design brief below, not built. Apple Music has no
  currently-playing API.

## Recognition fallback — design brief (not built)

The direction — Spotify primary, audio-recognition fallback off a board
feed — is the on-hold idea in `PLANNING.md` on `main`. When it is built:

- Formalize the song-source seam: a source interface with the existing
  `now_playing() -> (title, artist) | None` contract, plus a config key
  defaulting to `spotify`. The consumption seam already exists (one
  duck-typed call site in the poll loop; `ProPresenter` is
  source-agnostic).
- Validate config per active source (`load_config` already validates per
  mode; extend to per source).
- Per-source setup; the token hard-exit in `Spotify.__init__` must stop
  blocking a recognition-only bootstrap if that mode is ever wanted.
- The poll loop needs a third state — playing / idle (return None) /
  unavailable (raise, hold last state) — plus per-source cadence:
  recognition consumes seconds of captured audio per attempt against the
  shared poll tick. Add an explicit fallback trigger (e.g. consult the
  recognizer only after N quiet polls) so Spotify stays primary.
- Audio capture will break stdlib-only; the slide-copilot precedent (a
  small Swift helper) is the acceptable shape (Apple ShazamKit), or an
  HTTPS service (ACRCloud/AudD) drops into the existing urllib pattern.
