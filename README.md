## OutreachOS – AI-Powered Outreach & Intent Prototype

This is a **working prototype** of an AI-powered outreach & intent platform inspired by the problem statement:

- **Backend**: FastAPI
- **Database**: SQLite via SQLAlchemy (easy to upgrade to Postgres)
- **AI**: Local Ollama model (`phi3` by default) for research, scoring and outreach generation
- **Frontend**: Next.js 14 (App Router)

It demonstrates:

- AI **Outreach Agent** that generates personalized emails.
- AI **Research & Scoring Agents** that summarize an account from signals and produce an intent score.
- A simple **Live Intent Dashboard** page that calls the agents pipeline end‑to‑end.

---

## 1. Prerequisites

1. **Python 3.10+**
2. **Node.js 18+ and npm**
3. **Ollama** from `https://ollama.com`
4. Pull and run a small model (e.g. `phi3`)

In a terminal:

```bash
ollama pull phi3
ollama serve
```

Keep the `ollama serve` terminal open; it listens on `http://127.0.0.1:11434`.

---

## 2. Backend – Setup & Run (FastAPI + SQLite + Agents)

From the **project root**:

```bash
cd backend
python -m venv ..\.venv
..\ .venv\Scripts\Activate.ps1   # on Windows PowerShell
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Backend base URL: `http://127.0.0.1:8000`

### Backend API Endpoints

- **Health**
  - `GET /health` – simple health check.

- **Accounts**
  - `POST /api/accounts/` – create account.
  - `GET /api/accounts/` – list all accounts.

- **Outreach Agent**
  - `POST /api/outreach/` – generate a personalized email using Ollama.

    Example:

    ```bash
    curl -X POST http://127.0.0.1:8000/api/outreach/ \
      -H "Content-Type: application/json" \
      -d '{
        "name": "John Doe",
        "company": "Acme Corp",
        "pain": "SDRs spending too much time on manual research"
      }'
    ```

- **Intent / Research / Scoring Agents**
  - `POST /api/intent/research` – Research Agent  
    Request body (example):

    ```json
    {
      "account_profile": {
        "name": "Acme Corp",
        "industry": "B2B SaaS",
        "size": "200-500"
      },
      "signals": {
        "triggers": [
          { "type": "funding_round", "detail": "Series B last month" },
          { "type": "hiring_trend", "detail": "Hiring 5+ SDRs" }
        ]
      }
    }
    ```

  - `POST /api/intent/score` – Scoring Agent (takes research + signals).

  - `POST /api/intent/workflow` – **combined pipeline**  
    Runs:
    1. Research Agent → summarizes the account.
    2. Scoring Agent → returns `intent_score`, `stage`, `reason`.

    Response shape:

    ```json
    {
      "research": {
        "company_overview": "...",
        "icp_fit_score": 0.0,
        "key_pain_points": ["..."],
        "decision_makers": [ { "title": "...", "persona": "..." } ]
      },
      "scoring": {
        "intent_score": 0,
        "stage": "awareness",
        "reason": "..."
      }
    }
    ```

---

## 3. Frontend – Setup & Run (Next.js 14)

In a **separate terminal**, from the project root:

```bash
cd frontend
npm install
npm run dev
```

Frontend base URL: `http://localhost:3000`

### Frontend Pages

- `/` – simple dashboard entry with links.
- `/accounts` – lists accounts from the backend (`GET /api/accounts/`).
- `/intent` – **Live Intent Dashboard (Prototype)**:
  - Calls `POST /api/intent/workflow` with mock signals.
  - Displays:
    - Company overview and ICP fit score.
    - Key pain points.
    - Intent score, stage, and reason.

---

## 4. How This Maps to the Problem Statement

- **Captures Live Buyer Signals (Prototype)**  
  - Uses a simplified `signals.triggers` list to represent funding rounds, hiring trends, tech stack changes, etc.

- **Automatically Researches Accounts & Contacts**  
  - `Research Agent` (`run_research`) summarizes the company, extracts pain points, and surfaces decision‑maker personas.

- **Generates Personalized Outreach**  
  - `Outreach Agent` (`run_outreach`) generates personalized email subject + body based on name, company, and key pain.

- **Unifies GTM Workflow (MVP)**  
  - Backend agents pipeline (`/api/intent/workflow`) + Next.js UI show how signals → research → scoring → outreach can be unified.

You can extend this prototype by:

- Plugging in real data sources (G2, job boards, Crunchbase, product analytics, etc.).
- Adding a Routing / Personalization Agent and CRM sync.
- Replacing SQLite with Postgres and adding Redis + vector DB (e.g. Pinecone) for large‑scale RAG.
