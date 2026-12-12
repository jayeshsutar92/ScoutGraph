# Talent Market Scout Agent

An AI-powered talent market intelligence assistant built with **LangGraph**, **FastAPI**, **LangChain**, and **React + TypeScript**. Given a hiring prompt (for example, `"Data Analyst, Bangalore"` or `"Engineer, Texas"`), the agent parses hiring intent, pauses for human clarification when scope is ambiguous, queries live public job postings via the official Adzuna Jobs API, deduplicates listings across title variants, and enforces bounded broadening retries.

---

## 1. Overview

Hiring teams and recruiters often start with broad or underspecified requests that yield noisy job-board results or misleading compensation assumptions. **Talent Market Scout Agent** addresses this by combining:

- **Targeted Ambiguity Resolution:** Detects underspecified roles or missing geography up front and pauses cleanly for `1–3` clarifying questions instead of guessing blindly.
- **Grounded Live Data Ingestion:** Uses the official **Adzuna Jobs API** bound as a LangChain `@tool` (zero unauthorized scraping) with graceful HTTP `429` rate-limit and timeout resilience.
- **Deterministic Deduplication & Bounded Retries:** Normalizes job titles, company names, and canonical URLs to remove duplicate listings and caps query broadening at `retry_count <= 2`.

---

## 2. Implemented Architecture & Workflow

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
                                                                              └──[sufficient or retry_count == 2]──► END             │
                                                                                     ▲                                               │
                                                                                     └───────────────────────────────────────────────┘
```

### Core Components
- **Typed `ScoutState` (`backend/app/agent/state.py`):** Tracks `raw_request`, `role`, `location`, `seniority`, `work_mode`, `currency`, `is_clear`, `clarifying_questions`, `user_answers`, `search_plan`, `raw_postings`, `deduped_postings`, `retry_count`, and an ordered `run_notes` reducer (`operator.add`).
- **Human-in-the-Loop Clarification (`intake_node` & `clarify_node`):**
  - Clear prompts (e.g., `"Data Analyst, Bangalore"`) bypass clarification immediately.
  - Ambiguous prompts (e.g., `"Engineer, Texas"`) pause at `clarify_node` via LangGraph `interrupt()` and persist checkpoint state under `thread_id` until resumed via `Command(resume=...)`.
- **Adzuna `@tool` & Deduplication (`backend/app/agent/tools.py`):**
  - Maps target locations to Adzuna country codes and currencies (e.g., Bangalore → `in` / `INR`, Texas → `us` / `USD`, London → `gb` / `GBP`).
  - Handles HTTP `429`, `5xx`, and `httpx.TimeoutException` cleanly with bounded backoff.
  - Deduplicates listings across external IDs, stripped canonical URLs, and normalized `(company, title, location)` signatures while preserving the record with richer salary/description data.
- **Bounded Search Broadening (`broaden_search_node`):**
  - Retry 1 drops strict seniority prefixes and widens the window to 60 days (`pages=[1, 2]`).
  - Retry 2 widens the location filter and expands the window to 90 days.
  - Hard-capped at `retry_count <= 2`.

---

## 3. Tech Stack

- **Backend & Agent Orchestration:** Python 3.13, FastAPI, LangGraph (`StateGraph`, `MemorySaver`, `interrupt`, `Command`), LangChain (`@tool`, `with_structured_output`, `bind_tools`), `langchain-groq`, `langchain-google-genai`, Pydantic v2, `pydantic-settings`, `httpx`
- **Job Data Source:** Adzuna Jobs API (official REST API)
- **Frontend Workspace (`frontend/`):** React 19, TypeScript (strict), Vite, Tailwind CSS v4, `lucide-react`

---

## 4. Project Structure

```text
Joveo/
├── AGENTS.md                        # Root AI assistant session instructions
├── PROJECT_STATE.md                 # Living milestone tracker and architecture decisions
├── README.md                        # Project overview, architecture, setup, and API guide
├── .agents/
│   ├── instructions.md              # Workspace scope and operating manual
│   └── rules/                       # LangGraph, grounding, resilience, quality, security, Git rules
├── .skills/                         # Modular execution runbooks
├── backend/
│   ├── .env.example                 # Sanitized backend environment template
│   ├── requirements.txt             # Python dependencies
│   ├── app/
│   │   ├── .env.example             # App-level sanitized environment template
│   │   ├── main.py                  # FastAPI application entrypoint and CORS setup
│   │   ├── agent/
│   │   │   ├── state.py             # Typed ScoutState and initial state builder
│   │   │   ├── tools.py             # Adzuna @tool, country mapping, deduplication
│   │   │   ├── nodes.py             # Graph nodes (intake, clarify, plan, fetch, broaden)
│   │   │   └── graph.py             # StateGraph wiring, conditional edges, MemorySaver
│   │   ├── api/
│   │   │   └── routes.py            # /api/health, /api/scout/start, /api/scout/resume
│   │   ├── core/
│   │   │   ├── config.py            # Pydantic Settings loader
│   │   │   └── llm.py               # Groq / Google Gemini chat model factory
│   │   └── schemas/
│   │       └── scout.py             # Request/response Pydantic models
│   ├── samples/                     # Sample brief output directory
│   └── tests/
│       └── test_scout_graph.py      # Unit & FastAPI integration tests (mocked LLM/HTTP)
└── frontend/
    ├── package.json
    ├── tsconfig.json
    ├── vite.config.ts
    └── src/
        ├── App.tsx
        ├── App.css
        ├── index.css
        └── main.tsx
```

---

## 5. Local Setup & Running

### Prerequisites
- Python 3.11+ (verified with Python 3.13)
- Adzuna API credentials (`ADZUNA_APP_ID`, `ADZUNA_APP_KEY`)
- At least one supported LLM API key (`GROQ_API_KEY` or `GEMINI_API_KEY`)

### Backend Setup

1. Create and activate the virtual environment inside `backend/`:

   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. Create `backend/.env` from `backend/.env.example` and populate your own keys (never commit `.env`):

   ```ini
   ADZUNA_APP_ID=your_adzuna_app_id
   ADZUNA_APP_KEY=your_adzuna_app_key
   GROQ_API_KEY=your_groq_api_key
   GEMINI_API_KEY=your_gemini_api_key
   LLM_PROVIDER=auto
   GROQ_MODEL=llama-3.3-70b-versatile
   GEMINI_MODEL=gemini-2.5-flash
   HTTP_TIMEOUT_SECONDS=15.0
   MIN_POSTINGS_THRESHOLD=10
   ```

3. Run the FastAPI server from `backend/`:

   ```powershell
   uvicorn app.main:app --reload --port 8000
   ```

4. Run the backend verification test suite from `backend/`:

   ```powershell
   python -m unittest discover -s tests -v
   ```

---

## 6. API Endpoints

### `GET /health` & `GET /api/health`
Returns service liveness status:

```json
{ "status": "ok" }
```

### `POST /api/scout/start`
Starts a new Talent Market Scout workflow run for a hiring prompt.

- **Request Body:**
  ```json
  {
    "raw_request": "Engineer, Texas",
    "thread_id": "optional-custom-thread-id"
  }
  ```
- **Response (`paused` when clarification is required):**
  Returns `status: "paused"`, the active `thread_id`, `1–3` targeted `questions`, partially extracted slots, and `run_notes`.
- **Response (`fetched` when the request is already clear):**
  Returns `status: "fetched"`, `thread_id`, extracted slots (`role`, `location`, `seniority`, `work_mode`, `currency`), `raw_postings_count`, `deduped_postings_count`, `deduped_postings_preview` (up to 10 postings), `retry_count`, and `run_notes`.

### `POST /api/scout/resume`
Resumes a paused `thread_id` with the user's clarifying answers via LangGraph `Command(resume=...)`.

- **Request Body:**
  ```json
  {
    "thread_id": "active-paused-thread-id",
    "answers": "Senior Backend Software Engineer, Austin, hybrid"
  }
  ```
- **Response:**
  Returns `ScoutRunResponse` with `status: "fetched"`, updated slots, deduplicated posting counts/preview, `retry_count`, and `run_notes`. Returns HTTP `404` for an unknown `thread_id` or `409` if the thread is not awaiting input.

---

## 7. Upcoming Capabilities

- **Deterministic Compensation & Skill Analytics:** Pure-Python pay-period/currency normalization, disclosure-rate calculation, median and Q1–Q3 interquartile range math, once-per-posting canonical skill deduplication, and `40–50`-item batching for large datasets (`> 200` postings).
- **Confidence-Graded `MarketBrief` Synthesis:** Pydantic v2 `with_structured_output(MarketBrief)` brief generation with deterministic `High` / `Medium` / `Low` confidence tiers, hiring outlook classification, and JSON + Markdown formatters.
- **Interactive Frontend UI:** Strictly typed React + TypeScript + Tailwind interface for prompt intake, HITL clarification cards, and formatted/JSON brief exploration, alongside reproducible sample outputs and an architecture/failure-mode write-up.

---

## 8. AI-Assisted Development Disclosure

This project was developed with AI assistance using the **Gemini 4 Hydrogen** model alongside human architectural design, review, and verification.
