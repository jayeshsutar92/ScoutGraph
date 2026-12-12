from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.brief import MarketBrief


class ScoutStartRequest(BaseModel):
    """Request payload to start a Talent Market Scout run."""

    raw_request: str = Field(..., min_length=1, max_length=1000, description="User talent scout prompt.")
    thread_id: str | None = Field(default=None, description="Optional explicit LangGraph thread identifier.")


class ScoutResumeRequest(BaseModel):
    """Request payload to resume a paused HITL scout thread."""

    thread_id: str = Field(..., min_length=1, description="Active paused LangGraph thread identifier.")
    answers: str = Field(..., min_length=1, max_length=2000, description="User answers to clarifying questions.")


class PostingPreview(BaseModel):
    """Compact preview of a normalized, deduplicated job posting."""

    id: str
    title: str
    company: str
    location: str
    salary_min: float | None = None
    salary_max: float | None = None
    currency: str | None = None
    redirect_url: str | None = None


class ScoutRunResponse(BaseModel):
    """Response returned by /api/scout/start and /api/scout/resume."""

    status: Literal["paused", "completed"]
    thread_id: str
    questions: list[str] = Field(default_factory=list)
    role: str | None = None
    location: str | None = None
    seniority: str | None = None
    work_mode: str | None = None
    currency: str | None = None
    raw_postings_count: int = 0
    deduped_postings_count: int = 0
    deduped_postings_preview: list[PostingPreview] = Field(default_factory=list)
    retry_count: int = 0
    analytics_summary: dict[str, Any] = Field(default_factory=dict)
    market_brief: MarketBrief | None = None
    market_brief_markdown: str | None = None
    run_notes: list[str] = Field(default_factory=list)
