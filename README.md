# ScoutGraph — Talent Market Scout Agent

> Grounded talent-market intelligence built with **LangGraph**, **FastAPI**, **Pydantic v2**, and **React + TypeScript**. Turns ambiguous hiring prompts into auditable, deterministic Market Briefs backed by live Adzuna job postings.

---

## 1. The "Why" (Problem Statement)

Recruiters and hiring managers routinely spend hours cross-checking job boards for underspecified requests (such as *"Engineer, Texas"* or *"Developer, London"*). Conversely, asking a raw LLM for market benchmarks produces fabricated salary bands, miscounted skill frequencies, and opaque claims with no tie-back to live supply.

**ScoutGraph** closes that gap: it resolves ambiguity up front with the user, pulls live postings from an official jobs API, computes all market math in deterministic Python, and formats a confidence-graded brief with a full audit trail.

---

## 2. Requirements & Scope

- **Intent & Ambiguity Gate:** Accept natural-language hiring requests (`POST /api/scout/start`), letting clear queries proceed immediately while pausing ambiguous ones for 1–3 targeted clarifications (`POST /api/scout/resume`).
- **Grounded Live Supply:** Query the official **Adzuna Jobs API** via a LangChain `@tool` (no scraping), deduplicate cross-listing noise, and cap sparse-result retries.
- **Deterministic Briefs:** Separate quantitative math (salary percentiles, pay disclosure rate, skill counts) from LLM narrative synthesis, returning identical Pydantic-validated JSON and Markdown outputs alongside transparent `run_notes`.

---

## 3. Approach & Key Architectural Decisions

- **Explicit `StateGraph` vs. Unconstrained Chat Loop (`backend/app/agent/graph.py`, `state.py`):**
  - Modeled orchestration as a typed `StateGraph(ScoutState)` with explicit conditional edges (`route_after_intake`, `route_after_fetch`) rather than an open-ended agent loop.
  - *Trade-off:* Slightly more upfront schema wiring, in exchange for predictable control flow, inspectable checkpoints, and a hard cap on retries.
- **Human-in-the-Loop (`interrupt()` & `Command(resume=...)` in `backend/app/agent/nodes.py`):**
  - Ambiguous requests (e.g., `"Engineer, Texas"`) pause cleanly at `clarify_node` under a unique `thread_id` in `MemorySaver` and resume from the exact checkpoint on `Command(resume=...)`. Clear prompts (e.g., `"Data Analyst, Bangalore"`) bypass the pause completely.
  - *Trade-off:* `MemorySaver` keeps paused threads in process memory (fast for single-node runs; swappable to `SqliteSaver`/`PostgresSaver` for multi-worker persistence).
- **Pure-Python Deterministic Math vs. LLM Arithmetic (`backend/app/agent/analytics.py`):**
  - All quantitative work—posting deduplication, currency and pay-period annualization (`hourly × 2080`, `daily × 260`, `monthly × 12`), disclosure rate (`%`), linear-interpolated Q1/median/Q3 percentiles, and once-per-posting canonical skill frequencies—runs in pure Python. The LLM only synthesizes narrative via `.with_structured_output(MarketBrief)` (`backend/app/schemas/brief.py`).
- **Confidence Calibration & Dual Output (`backend/app/schemas/brief.py`, `frontend/src/components/BriefViewer.tsx`):**
  - Assigns deterministic confidence tags—**High** (`>= 25` deduped postings and `>= 30%` pay disclosure), **Medium** (`8–24` postings or `>= 25` with `< 30%` disclosure), and **Low** (`< 8` postings)—and exposes identical JSON and Markdown (`render_brief_markdown`) views in React.

```text
START ─► intake_node ─┬─[ambiguous]─► clarify_node (interrupt / Command) ─┐
                      └─[clear]───────────────────────────────────────────┴─► plan_search_node ─► fetch_postings_node
                                                                                                       │
                                                       ┌─[sparse & retry_count < 2]── broaden_search ◄─┤
                                                       └─[sufficient or retry_count == 2]──────────────┴─► analyze_market_node ─► write_brief_node ─► END
```

---

## 4. Challenges Solved

- **Context-Window Overflow (`> 200` Postings):** `chunk_postings` splits large result sets into 45-posting batches (`analyze_skills_with_batching`) for bounded extraction before merging canonical skill sets globally.
- **Sparse or Zero Search Results:** `broaden_search_node` enforces `retry_count <= 2`—first dropping strict seniority (`60d` window) and then widening location (`90d` window)—preventing infinite tool loops while logging every relaxation in `run_notes`.
- **Dirty Compensation & Duplicate Postings:** `compute_compensation_metrics` excludes missing/negative/outlier pay (`< $1,000` or `> $5,000,000` USD equivalent) and emits `"Insufficient disclosed salary data"` when `disclosed_count == 0`. `deduplicate_postings` collapses repeats across external `id`, stripped URL, and `(company, title, location)`, while `canonicalize_skill` merges aliases (`"Postgres"` → `"PostgreSQL"`, `"JS"` → `"JavaScript"`, `"React.js"` → `"React"`).
- **External API & LLM Failures:** `backend/app/agent/tools.py` wraps Adzuna calls in `HTTPX` (`15s` timeout) with bounded exponential backoff on HTTP `429` (`Retry-After`) and `5xx`/timeouts; nodes degrade gracefully via deterministic fallbacks (`_heuristic_intake`, `_fallback_merge_answers`, `_build_deterministic_brief`).

---

## 5. User Feedback & Iteration Loop

- **Clearer Inline HITL & Quick Presets:** Added the active `thread_id` badge and question list inside `frontend/src/components/ClarificationCard.tsx`, plus one-click preset chips (`"Data Analyst, Bangalore"` and `"Engineer, Texas"`) in `RequestBar.tsx` to contrast direct vs. paused flows immediately.
- **Transparent Auditability & UI Polish:** Added a collapsible `Run Notes & Audit Trail` panel in `BriefViewer.tsx` (surfacing clarifying Q&A, retry steps, and Adzuna predicted-salary notices), disabled the Vite DevTools floating left-margin overlay (`devtools: false` in `frontend/vite.config.ts`), and aligned the top-left brand badge and primary CTAs in high-contrast amber.
- **Frictionless Local Launch:** Added `start.bat` at the root to launch both FastAPI and Vite together while retaining standard two-terminal commands.

---

## 6. Quick Start & Verification

**Required `.env` keys:** Set `ADZUNA_APP_ID`, `ADZUNA_APP_KEY`, and either `GROQ_API_KEY` or `GEMINI_API_KEY` in `backend/.env` (from `backend/.env.example`), and `VITE_API_BASE_URL=http://127.0.0.1:8000` in `frontend/.env` (from `frontend/.env.example`).

- **One-Time Setup:** Create `backend\.venv` and `pip install -r backend/requirements.txt`; run `npm install` inside `frontend/`.
- **One-Click Launch (Windows):** Run `.\start.bat` (opens Backend at `http://127.0.0.1:8000` / `/docs` and Frontend at `http://localhost:5173`).
- **Manual Launch:**
  - Backend: `cd backend` → `.\.venv\Scripts\Activate.ps1` → `uvicorn app.main:app --reload --port 8000`
  - Frontend: `cd frontend` → `npm run dev`
- **API & Sample Runs:** Endpoints `GET /api/health`, `POST /api/scout/start`, and `POST /api/scout/resume`; live sample briefs under `backend/samples/clear_data_analyst_bangalore/` and `backend/samples/ambiguous_engineer_texas/` (`backend/samples/run_samples.py`).
- **Offline Verification:**
  - Backend (`unittest` / `pytest`-compatible): `cd backend` → `.\.venv\Scripts\python.exe -m unittest discover -s tests -v` (`test_scout_graph.py`, `test_analytics_and_brief.py`).
  - Frontend: `cd frontend` → `npm run lint` → `npx tsc --noEmit` → `npm run build`.

---

*Built with AI assistance using **Gemini 4 Hydrogen** alongside human architectural design, review, and verification.*
