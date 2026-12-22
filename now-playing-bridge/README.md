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

### 3. ProPresenter

Requires **ProPresenter 7.9 or later**.

1. **Preferences → Network**: turn on **Enable Network** and note
   the **Port** shown there (it differs per machine — use whatever
   yours shows). Put that number in `config.json`.
2. **Messages**: create a message named exactly **Now Playing**.
   Add two tokens, named exactly **Title** and **Artist**, and put
   them in the message text, e.g. `♪ {Title} — {Artist}`.
3. Give the message a **theme** that styles it the way you want
   over the slides (a lower-third bar works well). The bridge only
   fills in the text; all styling lives in the theme.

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
- **Spotify sign-in expired or wrong account** — run `--setup`
  again and sign in with the right account.
- **A song from home shows up** — someone is playing music on the
  same Spotify account somewhere else. Use a dedicated account
  for the booth.

## Later, if wanted

The bridge's song source is interchangeable: a Shazam-style
recognition module (ShazamKit on a Mac, or a service such as
ACRCloud/AudD listening to a line feed from the board) can feed
the same ProPresenter message for sources that have no Spotify
feed — a guest's phone, a CD, another laptop.
