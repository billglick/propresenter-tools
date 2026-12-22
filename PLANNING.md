# ProPresenter Tools — planning

Living planning doc for the project. The repo is the source of truth; keep
this file current as decisions land. Per-tool design detail lives in each
branch's `CLAUDE.md`; project context lives in `CLAUDE.md` on `main`.

## Where things stand (2026-12-22)

All four tools are prototypes, self-tested only. Nothing has run against the
church's ProPresenter install, Spotify account, or a real phone number yet.
Bill is now updating code in the branches himself.

## Next step for the project

Booth-test each tool against the real ProPresenter install at the church,
one tool at a time, before relying on any of them in a service. The
now-playing bridge is the most ready and the natural first test.

## Per-tool pending setup

### Now Playing Bridge (`dev/now-playing-bridge`)
- Create a free Spotify developer app under the church account and run the
  bridge's one-time `--setup` sign-in on the ProPresenter computer.
- Enable ProPresenter's network API and note the port.
- Create the "Now Playing" Message in ProPresenter with {Title} and
  {Artist} tokens.
- Use a dedicated booth Spotify account if possible: the bridge shows
  whatever the signed-in account plays anywhere, so a personal account also
  used at home would put home listening on the church screen.

### Parent Call Bridge (`dev/parent-call-bridge`)
- **Open decision: the number route.** Google Voice (free; texts forwarded
  to email, bridge polls the inbox — implemented but not live-tested,
  fragile) vs Twilio (about $1/month; instant webhook — but the bridge
  listens on localhost, so a tunnel is needed). Twilio was the recommended
  route when prototyped.
- Create the "Parent Call" Message in ProPresenter with the {Code} token.
- Keep the number inside the children's ministry; booth-test against the
  real ProPresenter install.

### Slide Co-Pilot (`dev/slide-copilot`)
- The prototype's matcher brain is proven on a scripted lyric feed. The
  unproven part is the ears: sung-lyrics transcription accuracy.
- **Open decision: the transcription route.** Apple Speech framework
  on-device (free; preferred first try on a Mac booth machine, via a small
  Swift helper) vs local Whisper (open-source and free; only hosted APIs
  cost money). Shazam-style fingerprinting does not apply — it identifies
  recordings, not live performances.
- Needs a clean board/vocal feed, not a room mic. Test in assist mode on a
  Sunday before any thought of auto-advance.

### Pronoun Converter (`dev/pronoun-converter`)
- Bill to review the sample conversion shipped on the branch
  (`sample-song-review.md`) and judge the rules against real songs.
- The workable form is a reviewed "You" variant imported as a second
  arrangement — live mid-song rewriting of the on-screen slide is not a
  supported ProPresenter API operation.

## Ideas on hold

- Audio-recognition fallback for the now-playing display (identifying a
  song from the board feed when there is no player feed — guest phone, CD,
  another laptop). Shazam has no public API; real routes are Apple
  ShazamKit or ACRCloud/AudD. Fallback only, never the primary feed.
- Apple Music now-playing: there is no currently-playing API; it is only
  readable from the Music app on a Mac. Not planned.
