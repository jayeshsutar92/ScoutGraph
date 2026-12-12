import operator
from typing import Annotated, Any, TypedDict


class ScoutState(TypedDict):
    """Typed LangGraph state for the Talent Market Scout Agent."""

    raw_request: str
    role: str | None
    location: str | None
    seniority: str | None
    work_mode: str | None
    currency: str | None
    is_clear: bool
    clarifying_questions: list[str]
    user_answers: str | None
    search_plan: dict[str, Any]
    raw_postings: list[dict[str, Any]]
    deduped_postings: list[dict[str, Any]]
    retry_count: int
    batch_analyses: list[dict[str, Any]]
    analytics_summary: dict[str, Any]
    market_brief: dict[str, Any] | None
    market_brief_markdown: str | None
    run_notes: Annotated[list[str], operator.add]


def build_initial_state(raw_request: str) -> ScoutState:
    """Construct a clean initial ScoutState for a new scout session."""
    return ScoutState(
        raw_request=raw_request.strip(),
        role=None,
        location=None,
        seniority=None,
        work_mode=None,
        currency=None,
        is_clear=False,
        clarifying_questions=[],
        user_answers=None,
        search_plan={},
        raw_postings=[],
        deduped_postings=[],
        retry_count=0,
        batch_analyses=[],
        analytics_summary={},
        market_brief=None,
        market_brief_markdown=None,
        run_notes=[],
    )
