# Changelog

## 1.3.0

### Added
- **AI on the hosted version.** `LLM_PROVIDER=anthropic` runs every agent on the Claude API
  (structured JSON output, automatic fallback model if a request is declined), so the free
  Render deployment no longer has to run in rules mode. Ollama remains the default for local,
  private use. Without a key, everything still falls back to rules.
- **Reply tracking.** Sent emails can be marked as replied, meeting booked, no reply or bounced.
  The intent score at the moment of sending is stored with each email.
- **Does the score predict replies?** A new dashboard chart shows the reply rate for each intent
  stage, plus reply-rate and meeting KPIs, so you can check that high-intent accounts really
  answer more often.
- **Follow-ups.** One click drafts the next email in a thread: a short nudge, then a polite
  break-up email. Sending a follow-up marks the previous email as "no reply".
- **Automatic buyer signals.** "Find new signals" checks public Greenhouse and Lever job boards
  for open sales roles, and Google News for funding, launches, leadership changes and
  expansion. Each signal links to its source and is never added twice; several outlets
  covering one story count once.
- **Fill from website.** Paste a company's website and OutreachOS fills in the name,
  description and industry, and saves the page to the account's knowledge base. Requests to
  private or internal network addresses are refused.
- **Optional email sending and reply detection.** With SMTP settings, approved emails can be
  sent from the app; with IMAP, replies and bounces are detected automatically.
- **Team accounts.** Admins add reps with their own email and password (Team page). Accounts
  have owners, and the dashboard and account list can be filtered to "My accounts". The shared
  `APP_PASSWORD` still works and signs in as an admin.
- **Editable signal weights** on the "How scoring works" page (admins only), with "Restore
  defaults".
- **Scheduled jobs** (GitHub Actions): a keep-alive ping so the free API never sleeps, and a
  daily job that finds new signals, checks for replies and re-scores changed accounts.

### Changed
- "Open in mail app" no longer marks an email as sent straight away; the app asks you to
  confirm once you've actually sent it.
- Demo data now includes replies, a booked meeting and a no-reply, so every new chart has data.

### Tests
- 67 backend tests (up from 39). The Claude API, mail servers and web sources are faked, so
  the suite never touches the network or a paid API.

## 1.2.0

### Added
- **Free hosted deployment** on Neon (Postgres), Render (API, via `render.yaml`) and Vercel
  (website), with a step-by-step guide in `docs/DEPLOY.md`.
- **Password sign-in** for hosted use (`APP_PASSWORD`). It uses signed, expiring tokens; the
  sign-in page and sign-out button are new; failed sign-ins are rate-limited. With no password set,
  local development stays open as before.
- **Postgres support.** `postgres://` and `postgresql://` URLs from hosting providers work as-is,
  and connections are checked before use.
- CI now runs the full test suite against both SQLite and Postgres.
- The sign-in page explains free-tier cold starts ("Waking up the server…").
- `start.ps1` detects when Windows Smart App Control blocks SQLAlchemy's compiled extension and
  installs the pure-Python build instead.

### Changed
- CSV export now downloads through the authenticated API client instead of a plain link.

## 1.1.0

### Fixed
- **Account analysis crashed (HTTP 500).** Building the retrieval query added a `filter` object to
  a list, so "Analyze", bulk analysis and demo seeding all failed. Three tests were failing on the
  previous version; all 31 now pass.
- **Emails could quote private intent data to the prospect.** Example: "I saw the recent news
  (visited pricing pages 5 times)". Website visits, content downloads and vendor-comparison
  signals still count towards the score, but they are no longer quoted in emails or account
  overviews, and the AI prompt forbids referencing them. A regression test covers this.
- Upgraded Next.js from 14.0.0, which had known security advisories, to 14.2.35. Removed the
  obsolete `experimental.appDir` config.
- The README described a different model (`phi3`) and an API shape that no longer existed.

### Added
- **A full product UI** replacing the 4-page prototype: dashboard, accounts, account workspace,
  outreach outbox, Intent Lab, and a "How scoring works" page. Includes light and dark themes and a
  responsive layout.
- **Next best action** for every account (analyze → add contact → draft → review → send → follow
  up), plus a prioritised action queue on the dashboard.
- **Management metrics:** an estimated rep time saved (with configurable assumptions), the
  outreach pipeline, signal mix, an 8-week activity trend, and an activity feed.
- **Bulk analysis** (`POST /api/accounts/analyze-all`, with an option to re-score only stale
  accounts).
- **CSV import and export** of accounts. The export is protected against spreadsheet formula
  injection.
- An email `sent_at` timestamp, and a lightweight startup migration that adds new columns to
  existing databases.
- A `/api/system/meta` scoring model, so the UI explains every score from the live configuration.
- Richer demo data covering each email state (draft, approved, sent).
- `start.ps1` one-command launcher, GitHub Actions CI (ruff, pytest, ESLint, build), 10 new
  backend tests, and the ESLint config.
