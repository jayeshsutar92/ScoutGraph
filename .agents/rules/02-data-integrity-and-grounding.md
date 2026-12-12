# Rule 02: Data Integrity & Grounding

## 1. Zero-Fabrication Mandate

Every quantitative claim in `MarketBrief` and `run_notes` must trace directly to fetched, deduplicated job postings from the current run:

- Total posting counts (`raw_postings` vs. `deduped_postings`).
- Top hiring employers and their observed posting counts.
- Salary median and interquartile range (25th percentile `Q1` – 75th percentile `Q3`).
- Disclosed vs. undisclosed compensation rates.
- Skill frequencies and top demanded skills.

Never invent, extrapolate, or substitute market numbers from LLM pretraining memory. If a metric cannot be computed (e.g., zero salary disclosures), state that explicitly in `run_notes` and `salary_band`.

## 2. Deterministic Python Computation (No LLM Arithmetic)

All quantitative aggregation must happen in pure, unit-testable Python functions—never ask an LLM to count, sort, average, or compute percentiles:

- **Pay-period & currency normalization**: Convert hourly, monthly, or daily rates to annualized values in a consistent currency before computing statistics; handle single-bound (`salary_min` only or `salary_max` only) vs. midpoint calculations consistently and document assumptions in `run_notes`.
- **Disclosure-rate calculation**: Compute `disclosed_count / len(deduped_postings)` strictly over postings with valid numeric pay data.
- **Canonical skill frequency deduplication**:
  - Merge known aliases to a canonical name (e.g., `"Postgres"` / `"PostgreSQL"` → `"PostgreSQL"`, `"JS"` / `"JavaScript"` → `"JavaScript"`, `"React.js"` → `"React"`).
  - Count each canonical skill **at most once per posting** so repeated mentions in a single job description do not inflate demand.

## 3. Bounded Chunking for Large Result Sets

- Whenever `len(deduped_postings) > 200`, split postings into bounded chunks (e.g., `40–50` postings per batch) before running batch extraction or analysis (`batch_analyses`), then aggregate deterministically across batches so context limits are respected without dropping data silently.
