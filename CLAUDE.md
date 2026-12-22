# Parent Call Bridge — context for Claude

Part of **ProPresenter Tools**. Project-wide context is in `CLAUDE.md` on
`main`; planning is in `PLANNING.md` on `main`. The repo is the project's
source of truth — pull `main` and the `dev/*` branches before working.

## What it does

A parent or children's worker texts a short pickup code to a phone number.
The bridge extracts the code and triggers a ProPresenter Message named
"Parent Call" with a {Code} token, showing the code on the audience screen
for exactly 120 seconds, then clears it — so a parent can be paged from the
main room without interrupting the service. Codes queue FIFO; the same
sender+code within 120 seconds is deduped; a sender is rate-limited to 5
codes per 10 minutes.

## Key facts

- `parent_call_bridge.py`, Python 3, standard library only. Modes:
  `--test CODE`, `--dry-run`, `--selftest`.
- Two ingestion modes:
  - `webhook` — a Twilio-style POST to 127.0.0.1:8766/sms (form fields or
    JSON). Instant; the number costs about $1/month; because the bridge
    listens on localhost, a tunnel is needed for a real webhook.
  - `imap` — polls the inbox that Google Voice forwards texts to. Free but
    fragile; implemented, **not live-tested**.
- The ProPresenter side resolves the message by name
  (`GET /v1/messages`), triggers it with the code token
  (`POST /v1/message/{id}/trigger`), and hides it after the display window
  (`GET /v1/message/{id}/clear`). Trigger retries (default 3); failures
  never crash the worker.

## Code format (Bill's rule, 2026-12-20)

Parent codes are **3–4 characters, any mix of letters and digits** — not
digits only. The config's `code_regex` extracts/validates them (default:
a standalone 3–4 character alphanumeric token), and `uppercase_code` is on
by default, so `ab12` displays and dedupes as `AB12`. Caution: ordinary
3–4 letter words match the default pattern and the first matching token
wins — stricter example patterns (require a digit, require a prefix,
exactly 4 characters) are in `PARENT_CALL_README.md`.

## State and caveats

- Prototype built 2026-12-20; its self-test passes 21 checks including a
  mock-ProPresenter end-to-end run. **Not tested against a real
  ProPresenter install, a real Twilio number, or a real Gmail inbox.** No
  church setup has been done.
- **Open decision: the number route** — Google Voice (free/fragile) vs
  Twilio (about $1/month, instant, recommended). See `PLANNING.md` on
  `main`.
- Keep the number inside the children's ministry.
