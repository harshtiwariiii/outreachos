# OutreachOS

**An AI outbound platform for sales development teams.** OutreachOS watches live buyer signals,
researches each target account, scores how ready it is to buy, and drafts a personalised email for
a rep to approve. That leaves reps more time for conversations and less for manual research.

The AI runs either **locally through [Ollama](https://ollama.com)** (prospect data never leaves
your machine, no per-call costs) or on the **Claude API** (works on free hosting, which has no GPU).
If the model is unavailable, every agent falls back to transparent rules, so the app keeps working.

![Pipeline overview dashboard](docs/screenshots/dashboard.png)

---

## Why it matters

| Problem for an SDR team | What OutreachOS does |
| --- | --- |
| Reps spend hours researching accounts before they write anything | The **Research Agent** writes an account brief, the pain points, and the roles to contact |
| Nobody knows which accounts to work first | A 0–100 **intent score** and buying stage rank every account, and the **Next best action** queue tells each rep what to do now |
| Generic cold emails get ignored | The **Outreach Agent** grounds each email in a real, public trigger event and the recipient's role |
| AI scores are a black box that managers don't trust | Every score is a **documented formula**: a rules score blended with AI judgement. The reason is shown on every account and the formula is on its own page |
| AI can send something embarrassing | **A human approves every email.** Drafts move draft → approved → sent, and private intent data (such as website visits) is never quoted to a prospect |
| Leadership can't see the impact | The dashboard shows estimated **rep time saved**, the **reply rate**, meetings booked, the stage funnel and weekly activity |
| Nobody knows if the scoring actually works | Every email remembers the intent score it was sent at, and the dashboard shows the **reply rate by score band** |
| Signals go stale because nobody logs them | **Signal connectors** read public job boards (Greenhouse, Lever) and the news every day |

## Features

- **Pipeline dashboard:** KPIs (time saved, hot accounts, average intent, emails sent, reply
  rate), a prioritised action queue, the buying-stage funnel, the outreach pipeline, **reply rate
  by intent stage**, signals by type, an 8-week activity trend, and a recent-activity feed.
  Switch between all accounts and "My accounts". Light and dark mode.
- **Automatic buyer signals:** "Find new signals" (per account, for all accounts, or daily on a
  schedule) checks Greenhouse and Lever job boards for open sales roles and Google News for
  funding, launches, leadership changes and expansion. Every signal links to its source and is
  never added twice.
- **Fill from website:** paste a domain and the app fills in the description and industry, and
  saves the page to the account's knowledge base.
- **Accounts:** search, filter by stage, and sort by intent. Analyze every account in one click,
  **import accounts from a CRM CSV** (duplicates are skipped and row errors reported), and
  **export to CSV** for Excel or Sheets (the export is protected against spreadsheet formula
  injection).
- **Account workspace:** an intent score ring with a rules-vs-AI breakdown, a research brief,
  buyer signals, contacts, a per-account **knowledge base (RAG)**, an outreach history, and an
  intent-score trend.
- **Outreach outbox:** generate drafts in a professional, friendly or direct tone, then edit,
  approve, and send — from your mail app, or straight from OutreachOS over SMTP. Record the
  outcome (replied, meeting booked, no reply, bounced) by hand or let IMAP reply detection do
  it, and draft **follow-ups** in one click.
- **Team accounts:** admins add reps with their own sign-in; accounts have owners.
- **Intent Lab:** run the agents on any company without saving it, then save it as a tracked
  account with one click.
- **How scoring works:** live system status, the scoring formula, **editable signal weights**,
  recency decay, stage thresholds, the ICP definition, and the ROI assumptions. Everything shown
  is read from the running configuration.

| Account workspace | Outreach outbox |
| --- | --- |
| ![Account](docs/screenshots/account.png) | ![Outreach](docs/screenshots/outreach.png) |

| Accounts | How scoring works |
| --- | --- |
| ![Accounts](docs/screenshots/accounts.png) | ![Scoring](docs/screenshots/scoring.png) |

## How it works

```mermaid
flowchart LR
    J[Job boards + news<br/>signal connectors] --> S
    S[Buyer signals<br/>funding · hiring · tool changes · visits] --> R
    K[Knowledge base<br/>call notes · website · news] -->|RAG retrieval| R
    R[Research Agent<br/>brief · pain points · personas] --> SC[Scoring Agent<br/>50% rules + 50% AI]
    SC --> A[(Analysis<br/>score · stage · reason)]
    A --> NBA[Next best action]
    A --> O[Outreach Agent<br/>personalised draft]
    O --> H{Human review}
    H -->|approve| SENT[Sent]
    SENT --> OUT[Reply · meeting · no reply]
    OUT -->|no reply| F[Follow-up draft] --> H
    OUT -.->|reply rate by score| SC
```

**Scoring formula** (see `/scoring` in the app):

```text
rules score = Σ (signal weight × recency factor) + ICP fit × 20        capped at 100
final score = 50% × rules score + 50% × AI score                       rules only when AI is offline
stage       = awareness < 25 ≤ interest < 50 ≤ consideration < 75 ≤ decision
```

Signals older than 30 days count 70%, and those older than 90 days count 40%. Accounts scoring
70 or more are flagged as **hot**.

## Tech stack

| Layer | Technology |
| --- | --- |
| Frontend | Next.js 14 (App Router), React 18, dependency-free SVG charts, plain CSS design tokens |
| Backend | FastAPI, Pydantic v2, SQLAlchemy 2 |
| Database | SQLite locally, Postgres in production (any `postgres://` URL works). New columns are added automatically on startup |
| AI | Ollama (`llama3.2:3b` + `nomic-embed-text` embeddings) locally, or the Claude API (`claude-opus-5-5`, structured outputs) when hosted |
| Integrations | Greenhouse & Lever job-board APIs, Google News RSS, SMTP / IMAP (all optional, all free) |
| Quality | pytest (67 tests on SQLite and Postgres, no model, network or mail server needed), ruff, ESLint, GitHub Actions CI |

---

## Deploy for free

The hosted version runs on **Neon** (Postgres), **Render** (API) and **Vercel** (website), all on free
tiers with no card on file, and password-protected. It runs in free rules mode; see *Staying free* in
the guide. Follow the 15-minute walkthrough in **[docs/DEPLOY.md](docs/DEPLOY.md)**.
GitHub Actions keep the free API awake and run the daily signal/reply job.

## Quick start

**Requirements:** Python 3.10+ and Node.js 18+. Ollama is optional but recommended.

### Windows: one command

```powershell
.\start.ps1 -Demo
```

This creates the virtual environment, installs dependencies, loads demo data, starts the API and
the UI in separate windows, and opens <http://localhost:3000>.

### Manual

```bash
# 1) Optional: local AI
ollama pull llama3.2:3b
ollama pull nomic-embed-text

# 2) Backend  →  http://localhost:8000  (interactive docs at /docs)
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
cd backend
pip install -r requirements.txt
copy .env.example .env          # macOS/Linux: cp .env.example .env
python -m app.seed              # optional: 6 fictional demo accounts (--ai for full AI analysis)
uvicorn app.main:app --reload

# 3) Frontend  →  http://localhost:3000   (in a second terminal)
cd frontend
npm install
npm run dev
```

On a fresh install, the dashboard also has a **Load demo data** button.

## Configuration

All settings are environment variables, or entries in `backend/.env` (see
[`backend/.env.example`](backend/.env.example)).

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./outreachos.db` | Any SQLAlchemy URL |
| `CORS_ORIGINS` | `http://localhost:3000,…` | Allowed frontend origins |
| `LLM_ENABLED` | `true` | `false` forces rules-only mode |
| `LLM_PROVIDER` | `ollama` | `ollama` (local) or `anthropic` (Claude API) |
| `ANTHROPIC_API_KEY` / `ANTHROPIC_MODEL` / `ANTHROPIC_EFFORT` | *(empty)* / `claude-opus-5-5` / `low` | Claude API settings |
| `OLLAMA_BASE_URL` / `OLLAMA_MODEL` / `EMBEDDING_MODEL` | `localhost:11434` / `llama3.2:3b` / `nomic-embed-text` | Local AI |
| `SELLER_COMPANY` / `SELLER_VALUE_PROP` | OutreachOS / … | Who the emails are written for |
| `ICP_INDUSTRIES` / `ICP_SIZES` | b2b saas, software, … / 50-200, … | Ideal customer profile used for fit scoring |
| `MINUTES_SAVED_PER_RESEARCH` / `MINUTES_SAVED_PER_EMAIL` | 20 / 10 | Assumptions behind the time-saved estimate |
| `HOT_SCORE_THRESHOLD` | 70 | When an account is flagged as hot |
| `APP_PASSWORD` | *(empty)* | When set, the app requires sign-in with this password. Always set it for hosted deployments |
| `SECRET_KEY` | *(derived)* | Signs login tokens (Render generates one automatically) |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USERNAME` / `SMTP_PASSWORD` / `SMTP_FROM_NAME` | *(empty)* / `587` | Optional: send approved emails from the app |
| `IMAP_HOST` / `IMAP_PORT` | *(empty)* / `993` | Optional: detect replies and bounces (uses the SMTP login) |

The frontend reads `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`). See
[`frontend/.env.example`](frontend/.env.example).

## API overview

Full interactive documentation is at **<http://localhost:8000/docs>**.

| Area | Endpoints |
| --- | --- |
| Accounts | `GET/POST /api/accounts` (`?owner=me\|unassigned\|<id>`), `GET/PATCH/DELETE /api/accounts/{id}` |
| Signals & enrichment | `POST /api/accounts/{id}/signals/refresh`, `POST /api/accounts/refresh-signals`, `POST /api/accounts/enrich-preview`, `POST /api/accounts/{id}/enrich` |
| AI pipeline | `POST /api/accounts/{id}/analyze`, `GET /api/accounts/{id}/analyses`, `POST /api/accounts/analyze-all` |
| CSV | `POST /api/accounts/import`, `GET /api/accounts/export` |
| Signals / contacts / knowledge | `POST`/`DELETE` under `/api/accounts/{id}/signals`, `/contacts`, `/knowledge` |
| Outreach | `POST /api/outreach/generate`, `GET /api/outreach/emails`, `PATCH`/`DELETE /api/outreach/emails/{id}`, `POST /api/outreach/emails/{id}/follow-up`, `POST /api/outreach/emails/{id}/send`, `POST /api/outreach/check-replies` |
| Dashboard | `GET /api/dashboard` |
| Playground (stateless) | `POST /api/intent/research`, `/api/intent/score`, `/api/intent/workflow`, `POST /api/outreach` |
| System | `GET /health`, `GET /api/system/status`, `GET /api/system/meta`, `PUT`/`DELETE /api/system/weights`, `POST /api/system/seed`, `POST /api/system/run-daily` |
| Team | `GET/POST /api/users`, `PATCH/DELETE /api/users/{id}` (admins) |
| Auth | `GET /api/auth/status`, `POST /api/auth/login` (password, or email + password), `GET /api/auth/me`. With `APP_PASSWORD` set, every other `/api` route needs `Authorization: Bearer <token>` |

## Development

```bash
cd backend && pytest -q && ruff check .      # tests use a fake LLM, so no Ollama needed
cd frontend && npm run lint && npm run build
```

CI runs both on every push ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)).

```text
backend/app/
  agents/      research, scoring, outreach agents · heuristics (rules + fallbacks) · rag
  services/    llm (Ollama / Claude) · pipeline · signal_sources · enrich · mailer · inbox · net
  routers/     accounts · outreach · intent · dashboard · system · users · auth
  models.py    SQLAlchemy models    schemas/  Pydantic request/response models
frontend/
  app/         dashboard · accounts · accounts/[id] · outreach · intent · scoring · team · login
  components/  UI kit, charts, email composer, app shell
```

## Roadmap

- Paid intent sources (G2 / Bombora) and website analytics as signal connectors
- CRM sync (HubSpot / Salesforce) and Gmail / Outlook OAuth sending
- Scheduled multi-step sequences and A/B testing of subject lines
- Postgres + pgvector for knowledge bases at scale

---

All companies and people in the demo data are fictional.
