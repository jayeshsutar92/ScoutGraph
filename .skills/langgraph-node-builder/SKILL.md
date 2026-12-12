# Skill: LangGraph Node Builder

## Purpose

Build, wire, and update the Talent Market Scout Agent's LangGraph `StateGraph`, strictly typed `ScoutState`, conditional edge routers, `MemorySaver` checkpointer, and `interrupt()` / `Command(resume=...)` human-in-the-loop (HITL) pause-resume workflow in `backend/app/agent/`.

## Trigger

Use this skill when creating or modifying:
- `ScoutState` fields or reducers
- Graph nodes (intake, clarify, plan, fetch, normalize/analyze, synthesize)
- Conditional edges (`route_after_intake` / `should_clarify`, `route_after_fetch` / `has_enough_postings`)
- FastAPI session start & resume endpoints interacting with `MemorySaver` and `Command(resume=...)`

## Step-by-Step Procedure

1. **Define or verify `ScoutState`** in `backend/app/agent/state.py` (or equivalent state module):
   - Include all 15 required keys: `raw_request`, `role`, `location`, `seniority`, `work_mode`, `currency`, `clarifying_questions`, `user_answers`, `search_plan`, `raw_postings`, `deduped_postings`, `retry_count`, `batch_analyses`, `market_brief`, `run_notes`.
   - Use strict Python type annotations (`TypedDict` / `Annotated` reducers where needed for `run_notes`).

2. **Implement modular, single-purpose nodes**:
   - **Intake node**: Parse `raw_request` into structured fields (`role`, `location`, `seniority`, `work_mode`, `currency`). If critical scope (e.g., `role` or `location` or ambiguous broad title like `"Engineer"`) is missing, populate `1–3` targeted `clarifying_questions`; otherwise leave `clarifying_questions` empty.
   - **Clarify node (HITL)**: Call `langgraph.types.interrupt({"questions": state["clarifying_questions"]})`. On resume, parse `user_answers` (handling vague or partial answers gracefully with documented defaults) and merge into state.
   - **Search plan & fetch nodes**: Build `search_plan`, invoke the jobs `@tool`, increment `retry_count` on sparse/broadened retries, and append transparent logs to `run_notes`.
   - **Normalize & analyze nodes**: Run deterministic Python dedupe, salary math, skill counting, and chunked batching (`>200` postings).
   - **Synthesize node**: Produce `market_brief` via `with_structured_output(MarketBrief)`.

3. **Wire explicit conditional edges**:
   - `route_after_intake` (`should_clarify`): returns `"clarify"` when `clarifying_questions` is non-empty, else `"plan_search"`.
   - `route_after_fetch` (`has_enough_postings`): returns `"broaden_search"` only when postings are below threshold **and** `state["retry_count"] < 2`; otherwise routes to `"analyze"` (enforcing `retry_count <= 2`).

4. **Compile with `MemorySaver` & wire FastAPI resume**:
   - Compile the `StateGraph` with `checkpointer=MemorySaver()`.
   - Invoke with `config={"configurable": {"thread_id": thread_id}}`.
   - Detect `__interrupt__` in graph output; return pending questions and `thread_id` to the client.
   - On `/resume` (or `/clarify`), invoke `graph.invoke(Command(resume=answers), config=...)`.

## Verification Checklist

- [ ] `ScoutState` contains all 15 required fields with strict type hints.
- [ ] Clear requests (e.g., `"Senior Backend Engineer, Bangalore, remote"`) bypass `interrupt()` completely.
- [ ] Ambiguous requests (e.g., `"Engineer, Texas"`) pause once via `interrupt()` with 1–3 questions and resume cleanly via `Command(resume=...)`.
- [ ] `route_after_intake` and `route_after_fetch` live in explicit conditional edge functions, with `retry_count <= 2` enforced.
- [ ] Unit tests verify both pause/resume and skip-clarify paths using `MemorySaver`.
