# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A cron-driven scraper for the Park Slope Food Coop member portal (`members.foodcoop.com/services`). Each run logs in, scrapes the shift calendar, diffs it against a local JSON history, and optionally auto-books a target shift (then notifies via macOS notification, ntfy push and Gmail).

There is no package manifest, test suite, or linter config. Dependencies (install manually): `beautifulsoup4`, `pytz`, `playwright` (then `playwright install chromium`), `google-api-python-client`, `google-auth-oauthlib`, `google-auth`.

## Running

Must be run from inside `coop_cron/` — imports use relative `sys.path.append('../utils/')` and the output file is the relative path `shifts.json`.

```bash
cd coop_cron
python coop_cron.py --username USER --password PASS                       # scrape + record only
python coop_cron.py --username USER --password PASS \
  --shift_title "Lifting" --target_date "2025-04-1[0-2]"                  # also auto-book
```

`--target_date` is a **regex** matched against the shift's `shift_time` string (e.g. `2025-04-10T05:00:00 EDT`); `--shift_title` must match the parsed title exactly. Both must be given for booking to be enabled. stdout is a one-line summary per run, historically appended to `coop_cron.log` by cron.

## Architecture

- `coop_cron/coop_cron.py` — single `CoopCron` class.
  - Auth: GET the login page for its `csrfmiddlewaretoken`, then POST the credentials. The browser session keeps the cookies, and login fails loudly if no `sessionid` is set.
  - `get_shift_calendar` fetches `/shifts/0/0/0/<today>`, then parses `div.col` day blocks → `a.shift` links. Shift ID comes from the link href; time from the `<b>` child, localized to US/Eastern.
  - `write_shifts_to_file` is the entry point: loads `shifts.json`, marks shifts no longer listed with `approx_time_deleted`, adds new ones with `approx_time_added`, and books matching target shifts (setting `booked: True`). Records are never removed — `shifts.json` is an append-only history keyed by shift ID.
  - Booking/cancel POST to `/shift_claim/<id>/` and detect success by regex on the response body text.
- `coop_cron/example.html` — saved sample of the portal's calendar page; use it to develop/verify parsing without hitting the site.
- `utils/ntfy.py` — `send_push()` for ntfy phone notifications, using only the standard library. It reads `NTFY_TOPIC` (and optionally `NTFY_SERVER`) and silently skips if the topic is unset. `CoopCron.notify` sends a push alongside email on every booking, and `__main__` sends a push if a run fails, then re-raises the error. The JSON API needs `priority` as an integer; `send_push` maps names like `'high'` to numbers.
- `utils/gmailer/gmailer.py` — `GMailer`, which sends email through the Gmail API with the send-only `gmail.send` scope. This was chosen deliberately over SMTP app passwords, which grant full mailbox access. `credentials.json` (Desktop OAuth client) and `token.pickle` are secrets.
  - `GMailer()` only loads or refreshes the token and never starts the browser sign-in, so cron can't hang. On a missing or revoked token it raises `RuntimeError` telling you to re-authorize.
  - One-time sign-in: `python gmailer.py --auth`. It listens on `0.0.0.0:8080` and prints the consent URL, so it works from a sandbox once you run `sbx port publish <sandbox> 8080:8080` on the host. `python gmailer.py --test ADDRESS` sends a test email.
  - If the Google Cloud OAuth app is in "Testing" status, refresh tokens expire after 7 days (`invalid_grant`). It must be "In production" to last.
  - The recipient is `NOTIFY_EMAIL_TO`, falling back to a hardcoded address in `CoopCron.notify`.

## Cloudflare workaround

The Coop site added a Cloudflare check that blocks plain `requests`. `utils/cf_bypass.py` (`CfSession`) replaces `requests` entirely: it drives a real Chromium via Playwright with a persistent profile (`utils/.cf_browser_profile/`) so the `cf_clearance` cookie persists across runs.

- GETs are page navigations that wait for the "Just a moment…" interstitial to clear. POSTs are `fetch()` calls run inside the page, so they use the browser's own cookies, UA and fingerprint. Don't move the cookies over to `requests`; `cf_clearance` is bound to the browser fingerprint.
- `CfSession.get/post` return a `CfResponse` with `.text`, `.status_code` and `.cookies` (a dict). `CoopCron` takes the session as its `http` argument and no longer manages cookies itself.
- Booking fetches a fresh `csrfmiddlewaretoken` from the `shift_claim` form, because Django rotates `csrftoken` on login.
- Headed mode is the default because headless is more likely to be blocked. `--headless` is opt-in. In this Linux sandbox, run headed under `xvfb-run -a`.
- Verified against the live site in Nov 2026: login, calendar scrape and booking all worked. Cloudflare passed without a visible challenge, so `_wait_for_challenge` hasn't been exercised yet.
