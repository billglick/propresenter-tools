# ProPresenter Tools — Parent Call: texted code → ProPresenter

Part of **ProPresenter Tools**, Bill's ProPresenter utilities for
Vineyard production. The other tool in this folder is the
ProPresenter Tools now-playing bridge (formerly SongProp), which
shows the current Spotify song as an overlay; this one shows
**parent call codes** from the children's ministry.

**How it works:** a parent or children's-ministry worker texts a
short code — 3–4 characters, any mix of letters and digits, like
the code on the child's check-in tag — to a phone number. A small script — the "bridge" — runs on the
ProPresenter computer, pulls the code out of the text, and triggers
a ProPresenter **Message** that puts the code on the audience
screen for exactly **2 minutes**, then clears it. If several codes
arrive, they line up and each gets its full 2 minutes, first in
first out. Only the code ever appears on screen — never a name.

Standard library only: any Mac or Windows machine with Python 3.9+
can run it, nothing to install.

---

## Choosing the phone number

Two ways for texts to reach the bridge. Pick one; the bridge side
is identical either way (the config's `source` setting).

### Option A — Twilio (recommended, ≈ $1/month)

A Twilio number receives the text and instantly posts it to the
bridge's local webhook endpoint. Fast (a second or two), reliable,
and the texts never pass through an email inbox.

- Cost: about $1/month for the number plus a fraction of a cent
  per text.
- Setup: see "Twilio setup" below. The bridge must be reachable by
  Twilio, which in practice means a small tunnel (e.g. Twilio's
  dev tools / a tunneling service) or running the webhook on a
  reachable host — details in the setup steps.

### Option B — Google Voice (free, more fragile)

A Google Voice number forwards each incoming text to a Gmail
address (Voice settings → "Forward messages to email"). The
bridge polls that inbox over IMAP and reads the code out of the
forwarded email.

- Cost: free.
- Trade-offs: slower (the poll interval, default 20 s, plus email
  delivery time), depends on Google Voice's email forwarding
  staying on, and needs the inbox password in the bridge config.
  Fine for a trial; Twilio is the steadier choice for a service.

---

## One-time setup

### 1. Bridge configuration

On the ProPresenter computer (Python 3.9+; check with
`python3 --version`):

1. Put this folder on the machine.
2. Copy `parent-call-config.example.json` to
   `parent-call-config.json`.
3. Fill in `propresenter_port` from step 2 below, and the settings
   for your chosen `source` (`webhook` or `imap`).

Config fields:

| Field | Meaning |
|---|---|
| `propresenter_host` / `propresenter_port` | ProPresenter network API address (port from ProPresenter's Network preferences) |
| `message_name` | Name of the ProPresenter Message to trigger (default `Parent Call`) |
| `code_token` | Token name inside the message (default `Code`) |
| `source` | `webhook` or `imap` |
| `webhook_host` / `webhook_port` / `webhook_path` | Where the bridge listens for Twilio posts (default `127.0.0.1:8766`, path `/sms`) |
| `imap_host` / `imap_port` / `imap_user` / `imap_password` / `imap_folder` / `imap_poll_seconds` | Inbox the bridge polls in `imap` mode (Gmail: `imap.gmail.com`, port 993; use an app password) |
| `display_seconds` | How long each code stays on screen (default 120) |
| `code_regex` | What counts as a code (default: a standalone 3–4 character letter/digit code — see "The code pattern" below) |
| `uppercase_code` | Show codes in ALL CAPS no matter how they were typed (default `true`); set `false` to keep the sender's exact case |
| `dedupe_seconds` | Same code from the same sender inside this window is ignored (default 120) |
| `rate_limit_max` / `rate_limit_window_seconds` | Max codes per sender per window (default 5 per 600 s) |
| `trigger_retries` | ProPresenter call retries before giving up on one code |
| `log_file` | Optional log file path (`parent-call.log`); every show/clear is logged with a timestamp |

No credentials live in the script — only in your local
`parent-call-config.json`, which you should not share.

### The code pattern

What counts as a code is decided by the `code_regex` config value
— a regular expression with one capturing group. The default is:

```
\b([A-Za-z0-9]{3,4})\b
```

That means: a standalone run of 3–4 letters or digits, in any
combination (`742`, `1234`, `KIDS`, `AB12` all count; `A7` and
`ABC12` do not). The bridge scans the text and takes the **first**
matching token as the code.

With `uppercase_code` on (the default), the code is converted to
upper case the moment it is extracted — before it is checked for
duplicates, counted against the rate limit, logged, or shown. So
`ab12` and `AB12` are the same code everywhere, and the screen
always shows `AB12`. Turn it off only if your check-in codes are
genuinely case-sensitive.

**One honest caution:** because letters are allowed, an ordinary
3–4 letter word in a text also matches the default pattern — if a
text says "running late for pickup", the bridge would take `for`
as a code. In practice the number is only known inside the
ministry and texts are usually just the code, but if stray words
ever reach the screen, tighten `code_regex`. Examples (paste one
in place of the default):

- **Require at least one digit** (kills plain words like `for`
  and `KIDS`, keeps `AB12` and `1234`):
  `\b((?=[A-Za-z0-9]*\d)[A-Za-z0-9]{3,4})\b`
- **Require a prefix word** — the text must say `CODE` before the
  code, e.g. `code ab12` (the word itself is case-insensitive;
  the code is still captured by the group):
  `(?i)\bCODE\s+([A-Za-z0-9]{3,4})\b`
- **Exactly 4 characters** (if your tags are always 4):
  `\b([A-Za-z0-9]{4})\b`

### 2. ProPresenter

Requires **ProPresenter 7.9 or later** (same as the now-playing
bridge).

1. **Preferences → Network**: turn on **Enable Network** and note
   the **Port** shown there. Put that number in the config.
2. **Messages**: create a message named exactly **Parent Call**.
   Add one token named exactly **Code** and put it in the message
   text, e.g. `Parent needed in the nursery — Code {Code}`.
3. Give the message a **theme** that styles it the way you want
   over the slides. The bridge only fills in the code; all styling
   lives in the theme.

### 3a. Twilio setup (Option A)

1. Create a Twilio account and buy a number with SMS capability
   (≈ $1/month).
2. The bridge listens on `127.0.0.1:8766` by default, which Twilio
   cannot reach directly. Expose the webhook with a tunnel
   (for example `ngrok http 8766`, or a permanent tunnel/host of
   your choosing) and note the public URL.
3. In the Twilio console, set the number's **Messaging → A message
   comes in** webhook to `https://<your-tunnel>/sms`, method
   **HTTP POST**.
4. Set `"source": "webhook"` in the config and run the bridge.

### 3b. Google Voice setup (Option B)

1. In Google Voice settings for the number, turn on **Forward
   messages to email** and note which Gmail address receives them.
2. In that Google account, enable IMAP and create an **app
   password** for the bridge.
3. Set `"source": "imap"` in the config, fill in `imap_user` and
   `imap_password` (the app password), and run the bridge.

---

## Booth test (no phone needed)

In a terminal, in this folder:

```
python3 parent_call_bridge.py --selftest
```

Runs the built-in checks: code extraction, dedupe and rate limits,
and a full simulated run against a mock ProPresenter — two codes
in, and the mock must see trigger → clear → trigger → clear, in
order, each after its display time. Nothing real is touched.

Then, against the real ProPresenter, with the config filled in:

```
python3 parent_call_bridge.py --test 1234
```

Code 1234 should appear on the audience screen and clear after a
few seconds (test mode caps the display at 15 s; the full
`display_seconds` applies in normal running). Add `--dry-run` to
any run to log the ProPresenter calls instead of making them —
handy for checking a config without touching the screen:

```
python3 parent_call_bridge.py --dry-run --test 1234
```

---

## Sunday routine

On the ProPresenter computer, before the service:

```
python3 parent_call_bridge.py
```

Leave the window open; Ctrl+C stops it. Behavior:

- A texted code appears within a second or two (Twilio) or within
  one poll interval (Google Voice).
- Each code shows for exactly `display_seconds` (default 2
  minutes), then clears. Codes queue first in, first out.
- Texts with no valid code are ignored and logged. The same code
  re-texted by the same sender within 2 minutes is not shown
  twice; a sender is capped at 5 codes per 10 minutes.
- If ProPresenter is unreachable, the bridge logs it, retries,
  keeps the queue, and never crashes.
- Every show and clear is written to the log with a timestamp, so
  there is a record of what was displayed and when.

## Abuse and privacy notes

- **Only codes are shown.** The message on screen contains the
  code and nothing else — no child's or parent's name, and
  nothing else from the text.
- **Only the issued format counts.** A text reaches the screen
  only if it contains something matching `code_regex` (default: a
  standalone 3–4 character letter/digit code, matching the
  check-in tags). Other texts are ignored. If your tags follow a
  stricter pattern, tighten the regex — see "The code pattern"
  above.
- **Dedupe and rate limits** keep a double-text or a prankster
  from flooding the screen: same sender + same code within
  2 minutes is dropped, and any sender is capped at 5 codes per
  10 minutes. Both are adjustable in the config.
- **Keep the number inside the ministry.** The number only needs
  to be known to the children's team and the check-in desk; it is
  not published to the congregation. Anyone who learns it could
  still only put a bare number on screen, briefly — but the
  quieter the number, the better.
- The bridge keeps a plain-text log of codes shown (code, sender
  number, timestamps) in `parent-call.log`. Treat that file as
  ministry-internal.

## Troubleshooting

- **"No ProPresenter message named 'Parent Call'"** — the message
  name in ProPresenter and `message_name` in the config must match
  exactly, capitals included. Same for the token name.
- **Connection refused / cannot connect** — ProPresenter's Network
  is off, or `propresenter_port` doesn't match the port in
  ProPresenter's Network preferences. If the bridge ever runs on a
  *different* computer than ProPresenter, set `propresenter_host`
  to the ProPresenter machine's IP address.
- **Codes arrive late (Google Voice mode)** — that is the poll
  interval plus email delivery; lower `imap_poll_seconds`, or
  switch to Twilio for near-instant display.
- **A code never appeared** — check the log: the text may have had
  no valid code, been a duplicate inside the dedupe window, or hit
  the rate limit. The log says which.
