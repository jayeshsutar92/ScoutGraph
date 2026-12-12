# Talent Market Scout Agent

An AI-powered talent market intelligence assistant built with **LangGraph**, **FastAPI**, **LangChain**, and **React + TypeScript**. Given a hiring prompt (for example, `"Data Analyst, Bangalore"` or `"Engineer, Texas"`), the agent parses hiring intent, pauses for human clarification when scope is ambiguous, queries live public job postings via the official Adzuna Jobs API, runs deterministic Python compensation and skill analytics, and produces a validated JSON + Markdown **Market Brief** with explicit confidence grades.

---

## 1. Overview

Hiring teams and recruiters often start with broad or underspecified requests that yield noisy job-board results or ungrounded salary estimates. **Talent Market Scout Agent** solves this by combining:

- **Targeted Ambiguity Resolution:** Detects underspecified roles or missing geography up front and pauses cleanly for `1–3` clarifying questions instead of guessing blindly.
- **Grounded Live Data Ingestion:** Uses the official **Adzuna Jobs API** bound as a LangChain `@tool` (zero unauthorized scraping) with graceful HTTP `429` rate-limit and timeout resilience.
- **Deterministic Analytics (Zero LLM Arithmetic):** Computes posting volume, recency, top employers, annualized compensation median and middle 50% (Q1–Q3), pay disclosure rate, and once-per-posting canonical skill frequencies in pure Python.
- **Large-Dataset Batching & Structured Briefs:** Splits datasets over `200` postings into bounded batches (`45` postings/batch) and outputs a strict Pydantic `MarketBrief` alongside rendered Markdown.
- **Single-Workspace HITL Web UI:** Clean React + TypeScript + Tailwind interface supporting prompt submission, inline clarification resume, formatted brief exploration, Markdown/JSON switching, and one-click export.

---

## 2. Architecture & Workflow

The orchestration engine is built as an explicit LangGraph `StateGraph` backed by a strictly typed `ScoutState` and an in-memory `MemorySaver` checkpointer:

```text
START
  │
  ▼
intake_node ──(route_after_intake)──┬──[is_clear == False]──► clarify_node (interrupt / Command(resume=...))
                                    │                                    │
                                    └──[is_clear == True]────────────────┴──► plan_search_node
                                                                                     │
                                                                                     ▼
                                                                             fetch_postings_node
                                                                                     │
                                                                             (route_after_fetch)
                                                                              ├──[sparse & retry_count < 2]──► broaden_search_node ──┐
                                                                              │                                                      │
                                                                              └──[sufficient or retry_count == 2]                    │
                                                                                     │                                               │
                                                                                     ▼                                               │
                                                                             analyze_market_node ◄───────────────────────────────────┘
                                                                                     │
                                                                                     ▼
                                                                             write_brief_node ──► END
```

### Confidence Tag Thresholds
Every insight and overall brief confidence grade is assigned deterministically from observed data volume and compensation transparency:
- **High:** `>= 25` deduplicated postings **and** `>= 30%` pay disclosure rate.
- **Medium:** `8–24` deduplicated postings (or `>= 25` postings when pay disclosure is `< 30%`).
- **Low:** `< 8` deduplicated postings (including `0`-result runs).

### Deterministic Grounding Guarantees
- **Deduplication (`backend/app/agent/tools.py`):** Merges duplicates across external IDs, stripped canonical URLs, and normalized `(company, title, location)` signatures while retaining the record with richer salary and description data.
- **Bounded Retries:** `broaden_search_node` is strictly capped at `retry_count <= 2` (first dropping strict seniority and widening the window to 60 days; then widening location scope and expanding to 90 days).
- **Compensation & Skills (`backend/app/agent/analytics.py`):** Annualizes hourly (`×2080`), daily (`×260`), and monthly (`×12`) pay rates, computes linear-interpolated Q1/median/Q3 percentiles, canonicalizes skill aliases (`"Postgres"` / `"PostgreSQL"`, `"JS"` / `"JavaScript"`, `"React.js"` / `"React"`, `"AWS"` / `"Amazon Web Services"`, `"K8s"` / `"Kubernetes"`), and counts each canonical skill at most once per posting.

---

## 3. Tech Stack

- **Backend & Agent Orchestration:** Python 3.13, FastAPI, LangGraph (`StateGraph`, `MemorySaver`, `interrupt`, `Command`), LangChain (`@tool`, `with_structured_output`, `bind_tools`), `langchain-groq`, `langchain-google-genai`, Pydantic v2, `pydantic-settings`, `httpx`
- **Job Data Source:** Adzuna Jobs API (official REST API)
- **Frontend:** React 19, TypeScript (strict), Vite 8, Tailwind CSS v4, `lucide-react`

---

## 4. Project Structure

```text
Joveo/
├── AGENTS.md                            # Root AI assistant session instructions
├── PROJECT_STATE.md                     # Living milestone tracker and architecture decisions
├── README.md                            # Full-stack overview, setup, samples, and API guide
├── start.bat                            # One-click Windows launcher for backend & frontend
├── .agents/                             # Workspace operating manual and engineering guardrails
├── .skills/                             # Modular execution runbooks
├── backend/
│   ├── .env.example                     # Sanitized backend environment template
│   ├── requirements.txt                 # Python dependencies
│   ├── app/
│   │   ├── .env.example                 # App-level sanitized environment template
│   │   ├── main.py                      # FastAPI application entrypoint and CORS setup
│   │   ├── agent/
│   │   │   ├── state.py                 # Typed ScoutState and initial state builder
│   │   │   ├── tools.py                 # Adzuna @tool, country mapping, deduplication
│   │   │   ├── analytics.py             # Deterministic demand, salary, skill, and batch engine
│   │   │   ├── nodes.py                 # Intake, clarify, plan, fetch, broaden, analyze, brief nodes
│   │   │   └── graph.py                 # StateGraph wiring, conditional edges, MemorySaver
│   │   ├── api/
│   │   │   └── routes.py                # /api/health, /api/scout/start, /api/scout/resume
│   │   ├── core/
│   │   │   ├── config.py                # Pydantic Settings loader
│   │   │   └── llm.py                   # Groq / Google Gemini chat model factory
│   │   └── schemas/
│   │       ├── scout.py                 # Request/response Pydantic models
│   │       └── brief.py                 # MarketBrief Pydantic v2 schema and Markdown renderer
│   ├── samples/
│   │   ├── run_samples.py               # Reproducible live runner for sample briefs
│   │   ├── clear_data_analyst_bangalore/
│   │   └── ambiguous_engineer_texas/
│   └── tests/
│       ├── test_scout_graph.py          # Graph, HITL, retry cap, dedupe, and FastAPI tests
│       └── test_analytics_and_brief.py  # Salary math, skill merging, >200 batching, brief tests
└── frontend/
    ├── .env.example                     # Sanitized VITE_API_BASE_URL template
    ├── package.json
    ├── vite.config.ts
    └── src/
        ├── App.tsx                      # Single-workspace HITL state flow
        ├── api/scoutClient.ts           # Typed FastAPI client
        ├── types/scout.ts               # Strict TypeScript interfaces mirroring backend schemas
        └── components/
            ├── RequestBar.tsx           # Prompt input and quick-try example chips
            ├── ClarificationCard.tsx    # Inline HITL clarifying-question card
            └── BriefViewer.tsx          # Formatted brief, Markdown/JSON toggle, and Run Notes
```

---

## 5. Local Setup & Running (Windows PowerShell)

### Prerequisites
- Python 3.11+ (verified with Python 3.13)
- Node.js 20+ and npm
- Adzuna API credentials (`ADZUNA_APP_ID`, `ADZUNA_APP_KEY`)
- At least one supported LLM API key (`GROQ_API_KEY` or `GEMINI_API_KEY`)

### Initial One-Time Setup
Before running either launch method below for the first time, set up dependencies and environment variables once:

1. **Backend dependencies & `.env`:**
   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   Copy-Item .env.example .env
   # Edit backend/.env and set ADZUNA_APP_ID, ADZUNA_APP_KEY, and GROQ_API_KEY (or GEMINI_API_KEY)
   ```
2. **Frontend dependencies & `.env`:**
   ```powershell
   cd frontend
   npm install
   Copy-Item .env.example .env
   ```

### Option A — One-Click Windows Launcher (`start.bat`)
After completing the initial one-time setup, double-click `start.bat` at the repository root in File Explorer or run it from the root terminal:

```powershell
.\start.bat
```

This opens two dedicated terminal windows (`Talent Market Scout - Backend` and `Talent Market Scout - Frontend`) and exposes:
- **Frontend:** `http://localhost:5173`
- **Backend API:** `http://127.0.0.1:8000`
- **Swagger Docs:** `http://127.0.0.1:8000/docs`

### Option B — Manual Two-Terminal Setup

1. **Terminal 1 — Backend Setup & Run:**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit backend/.env and set ADZUNA_APP_ID, ADZUNA_APP_KEY, and GROQ_API_KEY (or GEMINI_API_KEY)
uvicorn app.main:app --reload --port 8000
```

Run backend unit tests:
```powershell
cd backend
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

2. **Terminal 2 — Frontend Setup & Run:**
```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

Verify frontend lint, typecheck, and production build:
```powershell
cd frontend
npm run lint
npx tsc --noEmit
npm run build
```

---

## 6. API Endpoints

- **`GET /health` & `GET /api/health`:** Liveness check returning `{"status": "ok"}`.
- **`POST /api/scout/start`:** Accepts `{"raw_request": "...", "thread_id": "..."}`. Returns `status: "paused"` with `thread_id` and `1–3` clarifying `questions` when ambiguous, or `status: "completed"` with `analytics_summary`, `market_brief`, `market_brief_markdown`, and `run_notes` when clear.
- **`POST /api/scout/resume`:** Accepts `{"thread_id": "...", "answers": "..."}`, resumes the paused LangGraph thread via `Command(resume=...)`, and returns the completed `ScoutRunResponse`. Returns HTTP `404` for unknown `thread_id` or `409` if not awaiting input.

---

## 7. Reproducible Sample Runs (`backend/samples/`)

Generated against the live Adzuna Jobs API and Groq LLM (`openai/gpt-oss-120b`) via `backend/samples/run_samples.py`:

1. **Clear Request (`backend/samples/clear_data_analyst_bangalore/`):**
   - Prompt: `"Data Analyst, Bangalore"` (skips clarification; `0` clarifying questions needed).
   - Output: [brief.json](backend/samples/clear_data_analyst_bangalore/brief.json) & [brief.md](backend/samples/clear_data_analyst_bangalore/brief.md) (`49` deduplicated postings, `12.2%` pay disclosure, `INR 1,100,000 – INR 1,825,000` band, `Medium` confidence, `Competitive` outlook).
2. **Ambiguous Request with HITL Pause (`backend/samples/ambiguous_engineer_texas/`):**
   - Prompt: `"Engineer, Texas"` → paused via `interrupt()` with 3 targeted questions → resumed via `Command(resume="Senior Backend Software Engineer, Austin, Texas, hybrid")`.
   - Output: [clarification_qa.json](backend/samples/ambiguous_engineer_texas/clarification_qa.json), [brief.json](backend/samples/ambiguous_engineer_texas/brief.json) & [brief.md](backend/samples/ambiguous_engineer_texas/brief.md) (broadened from 3 initial results to `40` deduplicated postings in retry 1/2, `100%` pay disclosure, `USD 155,803 – USD 210,705` band, `High` confidence, `Favourable` outlook).

---

## 8. Known Limitations

- **Checkpointer Persistence:** `MemorySaver` stores active HITL threads in process memory; restarting the FastAPI server clears paused threads (switchable to `SqliteSaver` or `PostgresSaver` for durable production persistence).
- **Adzuna Salary Estimates:** Adzuna includes predicted salaries on a subset of listings (`salary_is_predicted == "1"`); these are surfaced transparently in `run_notes` rather than silently filtered out.
- **Static FX Reference Rates:** Cross-currency normalization uses static fallback rates when mixed currencies appear in a single query.
- **Skill Extraction Scope:** Skill frequencies rely on curated canonical patterns (plus bounded LLM extraction for datasets exceeding `200` postings) and depend on keyword presence inside Adzuna's posting snippets/descriptions.

---

## 9. AI-Assisted Development Disclosure

This project was developed with AI assistance using the **Gemini 4 Hydrogen** model alongside human architectural design, review, and verification.
