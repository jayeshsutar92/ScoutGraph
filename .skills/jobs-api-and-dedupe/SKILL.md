# Skill: Jobs API & Deduplication

## Purpose

Bind the official Adzuna Jobs API as a LangChain `@tool`, fetch live postings reliably with bounded retries (`429` / timeout handling, `retry_count <= 2`), and deduplicate postings across minor title and formatting variants in `backend/`.

## Trigger

Use this skill when implementing or updating:
- The Adzuna Jobs API client or LangChain `@tool` wrapper
- Country/currency mapping and query broadening logic
- Posting normalization and deduplication helpers

## Step-by-Step Procedure

1. **Bind Adzuna API as a LangChain `@tool`**:
   - Read `ADZUNA_APP_ID` and `ADZUNA_APP_KEY` strictly from environment/settings (`pydantic-settings` / `.env`)—never hardcode keys.
   - Define explicit Pydantic `args_schema` for tool inputs (`role`, `location`, `country`, `page`, `results_per_page`, optional `what_exclude`/`salary_min`).
   - Map locations to valid Adzuna country codes (e.g., India → `in`, United States → `us`, United Kingdom → `gb`) with explicit fallback notes in `run_notes`.

2. **Handle HTTP `429`, timeouts, and bounded retries**:
   - Use `httpx` with explicit request timeouts (e.g., `10–15s`).
   - On HTTP `429` or transient timeout/5xx, apply bounded backoff (e.g., `tenacity` or short async/sync retry) and never crash the graph.
   - For sparse-result query broadening (e.g., dropping seniority modifier or widening city → region/state), enforce `retry_count <= 2` via `route_after_fetch` and record every broadening attempt in `run_notes`.

3. **Normalize & deduplicate `raw_postings` → `deduped_postings`**:
   - Normalize title strings (lowercase, collapse whitespace, strip common location/shift suffixes like `"- Bangalore"`, `"(Remote)"`, `"Urgent"`).
   - Normalize company name (lowercase, strip punctuation and legal suffixes like `"Inc."`, `"Pvt Ltd"`, `"LLC"`).
   - Build a stable composite dedupe key: `(normalized_company, normalized_title, normalized_location_bucket)` plus fallback check on exact external `id` / `redirect_url`.
   - Preserve the richer posting record when merging duplicates (e.g., prefer the record with disclosed salary or longer description).
   - Record `raw_count` and `deduped_count` in `run_notes`.

## Verification Checklist

- [ ] No unauthorized web scraping or off-the-shelf labour-market analytics APIs are used.
- [ ] API credentials come exclusively from env vars and never appear in logs or responses.
- [ ] Simulated HTTP `429` / timeout errors degrade cleanly with diagnostic `run_notes` and zero unhandled exceptions.
- [ ] Duplicate listings with minor title/company formatting differences collapse deterministically into `deduped_postings`.
- [ ] Broadening retries strictly stop once `retry_count == 2`.
