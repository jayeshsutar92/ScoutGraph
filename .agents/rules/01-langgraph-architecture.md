# Rule 01: LangGraph Architecture & HITL Control Flow

## 1. Explicit `StateGraph` & Strictly Typed `ScoutState`

All agent orchestration in `backend/app/agent/` must use an explicit LangGraph `StateGraph` backed by a strictly typed `ScoutState` (`TypedDict` or Pydantic-compatible state schema) containing these exact fields:

- `raw_request`: Original user prompt string.
- `role`: Extracted or clarified target job title / role.
- `location`: Target geography (city, state, country, or region).
- `seniority`: Normalized seniority level (e.g., junior, mid, senior, lead, or unspecified).
- `work_mode`: Target work arrangement (`remote`, `hybrid`, `onsite`, or unspecified).
- `currency`: Expected compensation currency (e.g., `INR`, `USD`, `GBP`).
- `clarifying_questions`: List of `1–3` targeted questions generated when intake is ambiguous.
- `user_answers`: Captured answers supplied during resume.
- `search_plan`: Structured query parameters (keywords, location, country code, pages/filters) derived from clarified intent.
- `raw_postings`: Unfiltered job records returned by the jobs `@tool`.
- `deduped_postings`: Normalized, deduplicated job records.
- `retry_count`: Integer counter tracking fetch broadening/retry attempts.
- `batch_analyses`: Intermediate deterministic metrics/summaries when postings are chunked.
- `market_brief`: Final validated `MarketBrief` output object.
- `run_notes`: Ordered list of execution notes, caveats, retry logs, and degradation warnings.

## 2. Step 2 Human-in-the-Loop (HITL) Pause/Resume

- Ambiguous requests (missing critical parameters such as role, location, or scope) must pause **after intake** using LangGraph's native `interrupt()` primitive, persisting state via `MemorySaver` (checkpointer) with a deterministic `thread_id`.
- Ask **1–3 concise, targeted clarifying questions**—never overwhelm the user with unnecessary forms.
- Resume execution solely via `Command(resume=...)` with the user's answers, updating state and continuing to search planning.
- **Skip the pause immediately** when the initial request is already clear and actionable (e.g., `"Senior Backend Engineer, Bangalore, remote"`).

## 3. Conditional Edges & Bounded Retries

- Keep all graph routing decisions in explicit conditional edge functions:
  - `should_clarify` (via `route_after_intake` edge): branches to the HITL clarify node if `clarifying_questions` are needed, otherwise directly to search planning/fetching.
  - `has_enough_postings` (via `route_after_fetch` edge): branches to broadening/retry if results are sparse and `retry_count < 2`, or proceeds to analysis/synthesis once sufficient postings are collected or the retry cap is reached.
- Enforce a **hard cap of `retry_count <= 2`**. Never allow unbounded tool-calling loops.
