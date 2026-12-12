from typing import Literal

from pydantic import BaseModel, Field

ConfidenceLevel = Literal["High", "Medium", "Low"]
HiringOutlookStatus = Literal["Favourable", "Competitive", "Hard to fill"]


class BriefInsight(BaseModel):
    """Single grounded market insight backed by deterministic posting counts."""

    finding: str = Field(..., min_length=1, description="Grounded observation backed by fetched metrics.")
    confidence: ConfidenceLevel = Field(
        ...,
        description="Confidence tier assigned from posting volume and pay-disclosure thresholds.",
    )
    posting_count: int = Field(..., ge=0, description="Exact count of postings backing this insight.")


class BriefRecommendations(BaseModel):
    """Actionable hiring guidance grounded in observed market postings."""

    suggested_title: str = Field(..., min_length=1, description="Recommended canonical role title.")
    salary_band: str = Field(
        ...,
        min_length=1,
        description="Normalized annual salary band (Q1-Q3 / median) or explicit insufficient-data notice.",
    )
    top_skills: list[str] = Field(
        default_factory=list,
        description="Ordered list of top canonical skills observed across postings.",
    )


class HiringOutlook(BaseModel):
    """Overall market difficulty classification with one-line rationale."""

    status: HiringOutlookStatus
    reason: str = Field(..., min_length=1, description="Concise one-line rationale tied to market signals.")


class MarketBrief(BaseModel):
    """Structured Talent Market Scout intelligence brief."""

    summary: str = Field(..., min_length=1, description="2-3 sentence executive summary of the target market.")
    insights: list[BriefInsight] = Field(default_factory=list)
    recommendations: BriefRecommendations
    hiring_outlook: HiringOutlook
    run_notes: list[str] = Field(default_factory=list)


def render_brief_markdown(brief: MarketBrief) -> str:
    """Deterministically render a validated MarketBrief into clean Markdown."""
    lines: list[str] = [
        "# Talent Market Scout Brief",
        "",
        "## Executive Summary",
        brief.summary.strip(),
        "",
        "## Key Market Insights",
    ]

    if brief.insights:
        for item in brief.insights:
            lines.append(
                f"- **[{item.confidence} Confidence | {item.posting_count} postings]** {item.finding.strip()}"
            )
    else:
        lines.append("- No market insights were available for this query.")

    skills_text = ", ".join(brief.recommendations.top_skills) if brief.recommendations.top_skills else "None identified"
    lines.extend(
        [
            "",
            "## Hiring Recommendations",
            f"- **Suggested Title:** {brief.recommendations.suggested_title.strip()}",
            f"- **Salary Band:** {brief.recommendations.salary_band.strip()}",
            f"- **Top Skills:** {skills_text}",
            "",
            "## Hiring Outlook",
            f"- **Status:** {brief.hiring_outlook.status}",
            f"- **Reason:** {brief.hiring_outlook.reason.strip()}",
            "",
            "## Run Notes",
        ]
    )

    if brief.run_notes:
        for note in brief.run_notes:
            lines.append(f"- {note.strip()}")
    else:
        lines.append("- No additional run notes recorded.")

    return "\n".join(lines).strip() + "\n"
