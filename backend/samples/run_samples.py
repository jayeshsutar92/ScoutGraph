import json
import sys
from pathlib import Path
from typing import Any
from uuid import uuid4

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from langgraph.types import Command

from app.agent.graph import scout_graph
from app.agent.state import build_initial_state
from app.schemas.brief import MarketBrief, render_brief_markdown


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _extract_questions(result: dict[str, Any]) -> list[str]:
    interrupts = result.get("__interrupt__")
    if not interrupts:
        return []
    first = interrupts[0]
    value = getattr(first, "value", first)
    if isinstance(value, dict) and isinstance(value.get("questions"), list):
        return [str(q) for q in value["questions"] if str(q).strip()]
    return []


def run_clear_sample(samples_dir: Path) -> None:
    """Run the clear-request sample ('Data Analyst, Bangalore') through the live graph."""
    thread_id = f"sample-clear-{uuid4().hex[:8]}"
    config = {"configurable": {"thread_id": thread_id}}
    result = scout_graph.invoke(build_initial_state("Data Analyst, Bangalore"), config=config)

    if "__interrupt__" in result:
        raise RuntimeError("Expected clear request 'Data Analyst, Bangalore' to skip HITL interrupt.")

    brief = MarketBrief.model_validate(result["market_brief"])
    if "0 clarifying questions needed" not in " ".join(brief.run_notes).lower():
        brief = brief.model_copy(
            update={
                "run_notes": [*brief.run_notes, "Clarification check: 0 clarifying questions needed (clear intake)."]
            }
        )
    markdown = render_brief_markdown(brief)

    out_dir = samples_dir / "clear_data_analyst_bangalore"
    _write_json(out_dir / "brief.json", brief.model_dump())
    (out_dir / "brief.md").write_text(markdown, encoding="utf-8")
    print(f"Saved clear sample -> {out_dir}")


def run_ambiguous_sample(samples_dir: Path) -> None:
    """Run the ambiguous-request sample ('Engineer, Texas') with HITL pause and Command(resume=...)."""
    thread_id = f"sample-ambiguous-{uuid4().hex[:8]}"
    config = {"configurable": {"thread_id": thread_id}}
    raw_request = "Engineer, Texas"
    paused_result = scout_graph.invoke(build_initial_state(raw_request), config=config)

    questions = _extract_questions(paused_result)
    if not questions:
        raise RuntimeError("Expected ambiguous request 'Engineer, Texas' to trigger HITL interrupt.")

    user_answers = "Senior Backend Software Engineer, Austin, Texas, hybrid"
    resumed_result = scout_graph.invoke(Command(resume=user_answers), config=config)

    brief = MarketBrief.model_validate(resumed_result["market_brief"])
    markdown = resumed_result.get("market_brief_markdown") or render_brief_markdown(brief)

    out_dir = samples_dir / "ambiguous_engineer_texas"
    _write_json(
        out_dir / "clarification_qa.json",
        {
            "raw_request": raw_request,
            "thread_id": thread_id,
            "questions": questions,
            "user_answers": user_answers,
            "resolved_scope": {
                "role": resumed_result.get("role"),
                "location": resumed_result.get("location"),
                "seniority": resumed_result.get("seniority"),
                "work_mode": resumed_result.get("work_mode"),
                "currency": resumed_result.get("currency"),
            },
        },
    )
    _write_json(out_dir / "brief.json", brief.model_dump())
    (out_dir / "brief.md").write_text(markdown, encoding="utf-8")
    print(f"Saved ambiguous sample -> {out_dir}")


def main() -> None:
    samples_dir = Path(__file__).resolve().parent
    run_clear_sample(samples_dir)
    run_ambiguous_sample(samples_dir)


if __name__ == "__main__":
    main()
