# PROJECT_STATE.md — Talent Market Scout Agent

## Current Status

- **Phase**: Day 2 — Deterministic analytics engine (`analytics.py`), `MarketBrief` Pydantic v2 schema + Markdown renderer (`schemas/brief.py`), `analyze_market_node` & `write_brief_node`, and updated FastAPI `/api/scout/start` + `/api/scout/resume` endpoints are implemented and verified.
- **Next Step**: Build the React + TypeScript + Tailwind UI in `frontend/src/` (intake, HITL pause/resume, structured + JSON/Markdown brief view) and verify `npm run lint` and `npm run build`.

## Technology Stack

- **Backend & Orchestration**: Python, FastAPI, LangGraph (`StateGraph`, `MemorySaver`, `interrupt`, `Command`), LangChain (`@tool`, `with_structured_output`), Pydantic v2 (`pydantic`, `pydantic-settings`), `httpx`, `tenacity`, Adzuna Jobs API.
- **Frontend**: React 19, TypeScript (strict), Vite, Tailwind CSS v4, `lucide-react`.
- **Testing & Quality**: `pytest` (backend), ESLint + `tsc -b && vite build` (frontend).

## Explicit Architecture Decisions

1. **Strictly Typed `ScoutState` Schema**:
   - `raw_request`: Original user prompt string.
   - `role`: Extracted/clarified target role.
   - `location`: Target geography.
   - `seniority`: Target seniority level.
   - `work_mode`: `remote`, `hybrid`, `onsite`, or unspecified.
   - `currency`: Target compensation currency.
   - `clarifying_questions`: `1–3` targeted HITL questions when ambiguous.
   - `user_answers`: Captured answers from `Command(resume=...)`.
   - `search_plan`: Structured Adzuna search parameters.
   - `raw_postings`: Unfiltered records returned by the Adzuna `@tool`.
   - `deduped_postings`: Normalized, deduplicated postings.
   - `retry_count`: Broadening/retry counter (hard-capped at `retry_count <= 2`).
   - `batch_analyses`: Bounded chunks (`40–50` postings/batch) when `len(deduped_postings) > 200`.
   - `market_brief`: Final `MarketBrief` Pydantic v2 structured output.
   - `run_notes`: Ordered execution, retry, deduplication, and degradation log.

2. **Explicit Conditional Edges**:
   - `route_after_intake` (`should_clarify`): Routes to the HITL `interrupt()` clarify node when `clarifying_questions` is non-empty; skips directly to search planning when the prompt is already clear.
   - `route_after_fetch` (`has_enough_postings`): Routes to query broadening when results are sparse and `retry_count < 2`; routes to deterministic normalization/analysis once sufficient postings are retrieved or `retry_count == 2`.

3. **Deterministic Grounding & Confidence Thresholds**:
   - All posting counts, top employers, pay-period/currency normalization, disclosure rate, median, Q1–Q3 interquartile range, and once-per-posting canonical skill frequencies are computed deterministically in Python (zero LLM arithmetic).
   - **Confidence Thresholds**:
     - **High**: `>= 25` deduplicated postings **AND** `>= 30%` pay disclosure rate.
     - **Medium**: `8–24` deduplicated postings (or `>= 25` postings with `< 30%` pay disclosure for compensation-sensitive findings).
     - **Low**: `< 8` deduplicated postings (including `0`-result runs).

## 3-Day Milestone Checklist

### Day 1 — Foundation, Graph & Live Data Ingestion
- [x] Repository layout initialized (`frontend/`, `backend/`, `README.md`)
- [x] Governance backbone created (`AGENTS.md`, `PROJECT_STATE.md`, `.agents/`, `.skills/`)
- [x] Core settings (`backend/app/core/config.py`, `llm.py`), `.env.example`, and schemas (`ScoutState`, `ScoutStartRequest`, `ScoutResumeRequest`, `ScoutRunResponse`) in `backend/app/`
- [x] Adzuna Jobs API `@tool` (`search_adzuna_jobs`) with HTTP `429`/timeout handling and deterministic deduplication helper
- [x] LangGraph `StateGraph` with `MemorySaver`, `interrupt()` / `Command(resume=...)`, `route_after_intake`, and `route_after_fetch` (`retry_count <= 2`)
- [x] FastAPI endpoints (`/api/scout/start`, `/api/scout/resume`, `/health`) wired to `StateGraph`

### Day 2 — Deterministic Analytics, Synthesis, API & Minimal UI
- [x] Deterministic compensation normalizer (median, Q1–Q3, disclosure rate) and canonical skill counter (`>200` posting batching)
- [x] `llm.with_structured_output(MarketBrief)` synthesis + confidence grading + Markdown formatter
- [x] Wire full `MarketBrief` JSON + Markdown outputs into FastAPI endpoints (`/api/scout/start`, `/api/scout/resume`)
- [ ] React + TypeScript + Tailwind UI in `frontend/src/` (intake, HITL pause/resume, brief + JSON/Markdown view) passing `npm run lint` and `npm run build`

### Day 3 — Edge-Case Hardening, Tests, Samples & Final Docs
- [ ] Automated `pytest` suite covering HITL pause/resume, skip-clarify, `retry_count <= 2`, dedupe, salary math, `>200` batching, empty results, missing salaries, and `429`/timeouts
- [ ] Generate reproducible `backend/samples/` JSON + Markdown briefs for `"Data Analyst, Bangalore"` and `"Engineer, Texas"`
- [ ] Complete root `README.md` and 1-page architecture & failure-mode write-up
- [ ] Final repo hygiene check (`Jay <jayeshsutar312@gmail.com>`, no `.env` or confidential PDF)
