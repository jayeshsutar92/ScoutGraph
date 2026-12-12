from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from langgraph.types import Command

from app.agent.graph import scout_graph
from app.agent.state import build_initial_state
from app.schemas.brief import MarketBrief
from app.schemas.scout import (
    PostingPreview,
    ScoutResumeRequest,
    ScoutRunResponse,
    ScoutStartRequest,
)

router = APIRouter()


def _extract_interrupt_questions(result: dict[str, Any]) -> list[str]:
    """Extract clarifying questions from a LangGraph __interrupt__ payload."""
    interrupts = result.get("__interrupt__")
    if not interrupts:
        return []

    first = interrupts[0]
    value = getattr(first, "value", first)
    if isinstance(value, dict) and isinstance(value.get("questions"), list):
        return [str(q) for q in value["questions"] if str(q).strip()]
    if isinstance(value, list):
        return [str(q) for q in value if str(q).strip()]
    return [str(value)] if value else []


def _build_postings_preview(postings: list[dict[str, Any]], limit: int = 10) -> list[PostingPreview]:
    """Build a bounded preview list of deduplicated job postings."""
    previews: list[PostingPreview] = []
    for item in postings[:limit]:
        previews.append(
            PostingPreview(
                id=str(item.get("id") or ""),
                title=str(item.get("title") or ""),
                company=str(item.get("company") or ""),
                location=str(item.get("location") or ""),
                salary_min=item.get("salary_min"),
                salary_max=item.get("salary_max"),
                currency=item.get("currency"),
                redirect_url=item.get("redirect_url"),
            )
        )
    return previews


def _format_graph_result(thread_id: str, result: dict[str, Any]) -> ScoutRunResponse:
    """Serialize LangGraph invocation state into a ScoutRunResponse."""
    questions = _extract_interrupt_questions(result)
    raw_postings = list(result.get("raw_postings") or [])
    deduped_postings = list(result.get("deduped_postings") or [])

    if questions:
        return ScoutRunResponse(
            status="paused",
            thread_id=thread_id,
            questions=questions,
            role=result.get("role"),
            location=result.get("location"),
            seniority=result.get("seniority"),
            work_mode=result.get("work_mode"),
            currency=result.get("currency"),
            raw_postings_count=len(raw_postings),
            deduped_postings_count=len(deduped_postings),
            deduped_postings_preview=[],
            retry_count=int(result.get("retry_count") or 0),
            analytics_summary={},
            market_brief=None,
            market_brief_markdown=None,
            run_notes=list(result.get("run_notes") or []),
        )

    raw_brief = result.get("market_brief")
    brief_model = MarketBrief.model_validate(raw_brief) if isinstance(raw_brief, dict) else None

    return ScoutRunResponse(
        status="completed",
        thread_id=thread_id,
        questions=[],
        role=result.get("role"),
        location=result.get("location"),
        seniority=result.get("seniority"),
        work_mode=result.get("work_mode"),
        currency=result.get("currency"),
        raw_postings_count=len(raw_postings),
        deduped_postings_count=len(deduped_postings),
        deduped_postings_preview=_build_postings_preview(deduped_postings),
        retry_count=int(result.get("retry_count") or 0),
        analytics_summary=dict(result.get("analytics_summary") or {}),
        market_brief=brief_model,
        market_brief_markdown=result.get("market_brief_markdown"),
        run_notes=list(result.get("run_notes") or []),
    )


@router.get("/health")
def health_check() -> dict[str, str]:
    """Liveness check endpoint."""
    return {"status": "ok"}


@router.post("/scout/start", response_model=ScoutRunResponse)
def start_scout(payload: ScoutStartRequest) -> ScoutRunResponse:
    """Start a new Talent Market Scout workflow run."""
    thread_id = (payload.thread_id or "").strip() or str(uuid4())
    config = {"configurable": {"thread_id": thread_id}}
    initial_state = build_initial_state(payload.raw_request)
    result = scout_graph.invoke(initial_state, config=config)
    return _format_graph_result(thread_id, result)


@router.post("/scout/resume", response_model=ScoutRunResponse)
def resume_scout(payload: ScoutResumeRequest) -> ScoutRunResponse:
    """Resume a paused HITL Talent Market Scout thread with user answers."""
    config = {"configurable": {"thread_id": payload.thread_id}}
    snapshot = scout_graph.get_state(config)
    if not snapshot or not snapshot.values:
        raise HTTPException(status_code=404, detail=f"Thread '{payload.thread_id}' not found.")
    if not snapshot.next:
        raise HTTPException(status_code=409, detail=f"Thread '{payload.thread_id}' is not paused awaiting input.")

    result = scout_graph.invoke(Command(resume=payload.answers.strip()), config=config)
    return _format_graph_result(payload.thread_id, result)
