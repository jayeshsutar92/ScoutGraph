# Rule 03: Structured Outputs & Graceful Resilience

## 1. Pydantic Structured Output (`MarketBrief`)

Final brief generation must use LangChain/LLM structured output (`llm.with_structured_output(MarketBrief)`). Never use brittle regex extraction or free-text JSON parsing to construct the final response.

The `MarketBrief` Pydantic v2 schema must include:

- `summary`: Concise executive overview grounded in observed posting counts and market conditions.
- `insights`: List of structured insight items, each containing:
  - `finding`: Grounded observation backed by deterministic metrics.
  - `confidence`: `Literal["High", "Medium", "Low"]` assigned using explicit posting-count and pay-disclosure thresholds.
  - `posting_count`: Integer count of supporting postings (`>= 0`).
- `recommendations`: Actionable hiring guidance containing:
  - `suggested_title`: Recommended canonical job title for outreach/requisition.
  - `salary_band`: Grounded compensation band (or explicit `"Insufficient disclosed salary data"` notice).
  - `top_skills`: Ordered list of canonical high-frequency skills observed in the postings.
- `hiring_outlook`: Object containing:
  - `status`: `Literal["Favourable", "Competitive", "Hard to fill"]`
  - `reason`: One-line grounded rationale tied to supply/volume/compensation signals.
- `run_notes`: List of transparent operational notes (search filters, retry/broadening steps, deduplication counts, pay disclosure %, and any warnings).

## 2. Graceful Degradation & Error Handling

The backend and graph must never crash with unhandled 500s on real-world edge cases:

- **Empty results (`0` postings after retries)**: Return a valid `MarketBrief` with `Low` confidence, `posting_count=0`, honest `run_notes` explaining the zero-result outcome, and broadened search suggestions.
- **Missing salaries (`0%` or very low disclosure)**: Omit fabricated bands, set `salary_band` transparently, lower confidence accordingly, and note the disclosure gap in `run_notes`.
- **Vague follow-up answers during HITL resume**: Fall back to sensible defaults documented in `run_notes` instead of trapping the user in repeated interrupts.
- **HTTP `429` / Network Timeouts**: Catch transient API errors, respect bounded exponential backoff / retries within `retry_count <= 2`, and fall back gracefully with clear diagnostic `run_notes` if the upstream API remains unavailable.
