# Skill: Brief & Confidence Grader

## Purpose

Assign deterministic confidence grades (`High`, `Medium`, `Low`), synthesize grounded insights into the strict `MarketBrief` Pydantic schema via `with_structured_output(MarketBrief)`, and render consistent JSON and Markdown deliverables.

## Trigger

Use this skill when implementing or updating:
- `MarketBrief` and sub-models in `backend/app/schemas/`
- Confidence grading rules and hiring outlook classification
- LLM structured synthesis node and Markdown/JSON brief formatters

## Step-by-Step Procedure

1. **Enforce `MarketBrief` Pydantic v2 schema**:
   - `summary: str`
   - `insights: list[MarketInsight]` where each item has `finding: str`, `confidence: Literal["High", "Medium", "Low"]`, `posting_count: int`
   - `recommendations: HiringRecommendation` with `suggested_title: str`, `salary_band: str`, `top_skills: list[str]`
   - `hiring_outlook: HiringOutlook` with `status: Literal["Favourable", "Competitive", "Hard to fill"]`, `reason: str`
   - `run_notes: list[str]`

2. **Compute deterministic confidence tags before/alongside synthesis**:
   - Apply explicit project thresholds:
     - **`High`**: `deduped_count >= 25` **AND** `pay_disclosure_rate >= 0.30` (30%).
     - **`Medium`**: `8 <= deduped_count <= 24` (or `>= 25` postings when pay disclosure is `< 30%`, documented in `run_notes` for compensation insights).
     - **`Low`**: `deduped_count < 8` (including `0` postings).
   - Pass pre-computed deterministic stats (posting count, top employers, Q1/median/Q3, disclosure rate, top skills, computed confidence tier) into the LLM prompt so the model formats narrative without inventing numbers.

3. **Call `llm.with_structured_output(MarketBrief)`**:
   - Never parse free-text LLM output with regex or `json.loads` fallbacks on unstructured strings.
   - Validate or post-check that returned `posting_count` values and `confidence` tags align with the deterministic metrics; override or clamp if the LLM drifts, and log any fallback in `run_notes`.
   - For `0` postings, bypass or short-circuit safely to a deterministic `Low`-confidence empty-result `MarketBrief` with actionable broadening guidance.

4. **Render JSON and Markdown outputs**:
   - Provide a deterministic `to_markdown(brief: MarketBrief) -> str` formatter rendering Executive Summary, Insights (with `[Confidence | N postings]` badges), Recommendations, Hiring Outlook, and Run Notes cleanly for UI display and `backend/samples/` export.

## Verification Checklist

- [ ] `MarketBrief` validates strictly under Pydantic v2 with no missing required fields.
- [ ] Confidence grading matches `High` (`>=25` & `>=30%` disclosure), `Medium` (`8–24`), and `Low` (`<8`).
- [ ] Zero-posting and zero-salary cases produce valid `MarketBrief` objects with `Low` confidence and honest `run_notes`.
- [ ] JSON and Markdown outputs serialize identically from the same `MarketBrief` object.
