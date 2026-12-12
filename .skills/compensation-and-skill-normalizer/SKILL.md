# Skill: Compensation & Skill Normalizer

## Purpose

Compute all compensation statistics, pay disclosure rates, canonical skill frequencies, and large-dataset (`>200` postings) chunking in deterministic Python functions—eliminating LLM arithmetic and guaranteeing grounded metrics.

## Trigger

Use this skill when building or modifying:
- Salary extraction, pay-period/currency normalization, and percentile calculations
- Skill extraction and alias canonicalization
- Batch chunking logic for `len(deduped_postings) > 200`

## Step-by-Step Procedure

1. **Separate disclosed vs. undisclosed compensation**:
   - Inspect each posting's `salary_min`, `salary_max`, `salary_is_predicted`, and currency/period metadata.
   - Exclude missing, `<= 0`, or non-numeric pay values from salary statistics, and track `disclosed_count` separately.
   - Compute `disclosure_rate = disclosed_count / len(deduped_postings)` (or `0.0` when `deduped_postings` is empty).

2. **Normalize pay period and currency deterministically**:
   - Convert hourly (`* 2080`), daily (`* 260`), or monthly (`* 12`) rates to annual figures when period metadata or explicit description markers indicate non-annual pay.
   - Compute a single representative annual point per disclosed posting (midpoint `(min + max) / 2` when both bounds exist, or the single provided bound).
   - Keep currency aligned with target market (`INR`, `USD`, `GBP`, etc.) and log any filtered/excluded outliers or mixed-currency exclusions in `run_notes`.

3. **Compute Median and Q1–Q3 Interquartile Range**:
   - Compute `median` (50th percentile), `q1` (25th percentile), and `q3` (75th percentile) in Python (`statistics` / linear interpolation percentile helper) over the sorted list of disclosed annual values.
   - If `disclosed_count == 0`, return `None` for band numbers and emit an explicit `"Insufficient disclosed salary data"` marker; if `disclosed_count < 3`, note the tiny sample caveat in `run_notes`.

4. **Canonicalize & count skills once per posting**:
   - Maintain an explicit canonical alias dictionary (e.g., `"postgres"` / `"postgresql"` → `"PostgreSQL"`, `"js"` / `"javascript"` → `"JavaScript"`, `"ts"` / `"typescript"` → `"TypeScript"`, `"py"` / `"python"` → `"Python"`, `"k8s"` / `"kubernetes"` → `"Kubernetes"`, `"powerbi"` / `"power bi"` → `"Power BI"`).
   - Extract matched skills into a `set[str]` **per posting** before incrementing global counts, ensuring each skill is counted at most once per posting.

5. **Handle `len(deduped_postings) > 200` via bounded batching**:
   - When `len(deduped_postings) > 200`, slice postings into bounded batches of `40–50` items (`batch_analyses`).
   - Run per-batch extraction/summarization over each chunk and merge results deterministically (summing per-posting skill sets, employer counts, and disclosed salary arrays across all batches).

## Verification Checklist

- [ ] Zero LLM calls perform counting, percentile math, or currency conversion.
- [ ] Disclosed vs. undisclosed postings are tracked separately and `disclosure_rate` is exact.
- [ ] `"Postgres"` and `"PostgreSQL"` in the same posting count as `1` mention of `"PostgreSQL"`.
- [ ] `>200` posting fixtures split cleanly into `40–50`-item chunks in `batch_analyses` without losing records.
- [ ] Unit tests cover empty postings, zero-salary datasets, single-bound salaries, and alias deduplication.
