# ProPresenter Tools — Now Playing: Spotify → ProPresenter

Shows the song currently playing from Spotify as an on-screen
"Now Playing" overlay in ProPresenter, on top of the announcement
loop (or any slides), before and after the service.

**How it works:** a small script (the "bridge") runs on the
ProPresenter computer. Every few seconds it asks Spotify's cloud
what the church Spotify account is playing — the music can be
playing on *any* device signed into that account (the iPad,
another computer, the ProPresenter machine itself). When the song
changes, the bridge fills in the title and artist in a ProPresenter
**Message** and shows it; when the music stops, it hides it.

Nothing is installed on the iPad or the playback device. The only
requirement is that playback uses the same Spotify account the
bridge signed into — so if that account is also used personally
elsewhere, whatever it plays there would show up too. A dedicated
booth account avoids that.

---

## One-time setup

### 1. Spotify developer app (free, ~5 minutes)

1. On any computer, go to <https://developer.spotify.com/dashboard>
   and sign in with the **church Spotify account**.
2. **Create app** — any name (e.g. "Vineyard Now Playing").
3. In the app's settings, add this **Redirect URI** exactly:
   `http://127.0.0.1:8765/callback`
4. Copy the **Client ID** and **Client secret** into the bridge's
   `config.json` (next step).

### 2. Bridge configuration

On the ProPresenter computer (Python 3.9+; on a Mac it's usually
already there — check with `python3 --version`):

1. Put this folder on the machine.
2. Copy `config.example.json` to `config.json`.
3. Fill in `spotify_client_id` and `spotify_client_secret` from
   step 1, and `propresenter_port` from step 3 below.

The example file is multi-line and commented — each setting is
explained right where it lives. Lines starting with `#` are
comments and are ignored by the bridge, so the notes can stay in
your copy. (A JSON-aware editor may flag the `#` lines; that is
fine.) Only `propresenter_port` is needed for the `--setup-message`
step below — the Spotify keys are needed for `--setup` and for
running the bridge.

### 3. ProPresenter

Requires **ProPresenter 7.9 or later**.

**Turn on the network API.** **Preferences → Network**: turn on
**Enable Network** and note the **Port** shown there (it differs per
machine — use whatever yours shows). Put that number in
`config.json` as `propresenter_port`.

**Create the "Now Playing" Message.** The bridge fills in a
ProPresenter **Message** — a text overlay with *tokens* (named
placeholders) that the bridge replaces with the current song's title
and artist. The easiest way to create it is to let the bridge do it.
In a terminal, in this folder:

```
python3 now_playing_bridge.py --setup-message
```

That creates a Message named **Now Playing** with **{Title}** and
**{Artist}** tokens, attached to one of your themes. If ProPresenter
has several themes it lists them and asks you to name one in
`config.json` (`"message_theme": "..."`); run it again after setting
that. If it has no themes at all, create one first (see below), then
run it again. Running it when the Message already exists does
nothing.

To create it by hand instead — or to see exactly what that command
does:

1. Open **Messages** — from **Show Controls** below the preview
   window (the paper-plane icon), the toolbar, or **View →
   Messages** (Ctrl-M / Cmd-M).
2. Click **+** (upper right) to add a message. Name it exactly
   **Now Playing** — the bridge matches this name
   character-for-character.
3. Click **Edit** (upper right) to expand the Message Detail
   controls.
4. Attach a **Theme** — next to **Theme:** (older builds:
   **Template:**), click the checkerboard thumbnail and pick a
   theme. The theme *is* the layout: it decides where the text
   appears and how it looks. The bridge only fills in the text.
5. Add the two tokens — under **Add Token…**, type **Title** and
   press **Enter** (or click **+**); it drops into the message text
   as `{Title}`. Repeat with **Artist** → `{Artist}`. Token names
   are case-sensitive, so match `Title` and `Artist` exactly.
6. Lay out the text — with both tokens in, the message text is
   essentially `♪ {Title} — {Artist}` (rearrange or add text around
   the tokens as you like).
7. Set **Dismiss** to **Manually** — the bridge shows and hides the
   message itself; you don't want it auto-hiding mid-song.
8. Smoke-test — click **Show**: the message should appear on the
   audience screen in the theme's style (tokens empty until the
   bridge fills them). **Hide** it when done.

**The gotcha that breaks API-filled messages:** the *Message* must
own the tokens. Typing `{Title}` only inside the Theme is not
enough — the bridge can only fill tokens the Message itself defines
(that is what "Add Token" in step 5 does).

**Give it a look.** The theme controls where the message text
appears and how it looks — a lower-third bar over the slides works
well for a now-playing display. Adjust it in ProPresenter (Messages
→ Edit, checkerboard next to **Theme:**); the bridge only fills in
text, all styling lives in the theme.

### 4. First run

In a terminal, in this folder:

```
python3 now_playing_bridge.py --setup
```

A browser opens — sign in with the church Spotify account and
approve. Then verify the ProPresenter side:

```
python3 now_playing_bridge.py --test
```

A sample song should appear on the audience screen for 5 seconds.

---

## Sunday routine

On the ProPresenter computer, before the service:

```
python3 now_playing_bridge.py
```

Leave the window open; Ctrl+C stops it (it hides the message on
the way out). Behavior:

- A new song appears within about 5 seconds of starting.
- Pausing or stopping hides the overlay after ~10 seconds
  (`hide_after_polls` × `poll_seconds` in `config.json`).
- Network hiccups are logged and retried; the bridge keeps
  running.

## Troubleshooting

- **"No ProPresenter message named 'Now Playing'"** — the message
  name in ProPresenter and `message_name` in `config.json` must
  match exactly, capitals included. Same for the token names.
- **Connection refused / cannot connect** — ProPresenter's
  Network is off, or `propresenter_port` doesn't match the port in
  ProPresenter's Network preferences. If the bridge ever runs on a
  *different* computer than ProPresenter, set `propresenter_host`
  to the ProPresenter machine's IP address instead.
- **`--setup-message` says ProPresenter has several themes** — pick
  the one you want for the now-playing look by adding
  `"message_theme": "<theme name>"` to `config.json`, then run
  `--setup-message` again (it lists the theme names it found).
- **`--setup-message` says there are no themes** — create one in
  the Theme Editor first; the theme is what positions and styles
  the message text. Then run `--setup-message` again.
- **`--setup-message` says the message already exists** — nothing
  is wrong; it will not create a second one. Edit or delete it in
  ProPresenter (Messages → Edit) if you want it rebuilt.
- **"Spotify sign-in expired or revoked — run once with `--setup`
  again"** — the saved sign-in stopped working (revoked or expired
  on Spotify's side). Run `--setup` again and sign in with the
  right account.
- **A song from home shows up** — someone is playing music on the
  same Spotify account somewhere else. Use a dedicated account
  for the booth.

## Later, if wanted

The ProPresenter side of the bridge is source-agnostic — it just
fills a Message's {Title}/{Artist} tokens — so a different song
source could feed the same message: a Shazam-style recognition
module (ShazamKit on a Mac, or a service such as ACRCloud/AudD
listening to a line feed from the board) could fill the same tokens
for sources that have no Spotify feed — a guest's phone, a CD,
another laptop. Adding such a source means adding code to the
bridge; it is not built yet.
