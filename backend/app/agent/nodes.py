import json
import re
from typing import Any, Callable, Literal

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.types import interrupt
from pydantic import BaseModel, Field

from app.agent.analytics import build_analytics_summary
from app.agent.state import ScoutState
from app.agent.tools import (
    deduplicate_postings,
    resolve_country_and_currency,
    search_adzuna_jobs,
)
from app.core.llm import get_chat_model
from app.schemas.brief import (
    BriefInsight,
    BriefRecommendations,
    HiringOutlook,
    HiringOutlookStatus,
    MarketBrief,
    render_brief_markdown,
)

_GENERIC_ROLES = {
    "engineer",
    "developer",
    "programmer",
    "analyst",
    "manager",
    "consultant",
    "specialist",
    "architect",
    "designer",
    "lead",
    "intern",
    "associate",
}

_SENIORITY_PATTERN = re.compile(
    r"\b(intern|junior|jr\.?|entry[- ]level|mid[- ]level|senior|sr\.?|staff|principal|lead|manager|director)\b",
    re.IGNORECASE,
)
_WORK_MODE_PATTERN = re.compile(r"\b(remote|hybrid|onsite|on-site|in-office)\b", re.IGNORECASE)


class IntakeExtraction(BaseModel):
    """Structured extraction of a talent market scout request."""

    role: str | None = Field(default=None, description="Specific target role or job title if identifiable.")
    location: str | None = Field(default=None, description="Target city, state, country, or region.")
    seniority: str | None = Field(default=None, description="Target seniority level if mentioned.")
    work_mode: Literal["remote", "hybrid", "onsite"] | None = Field(
        default=None,
        description="Work arrangement if explicitly stated.",
    )
    currency: str | None = Field(default=None, description="ISO currency code inferred from location or request.")
    is_clear: bool = Field(
        description="True when both a specific role (not generic like 'Engineer') and location are clear."
    )
    clarifying_questions: list[str] = Field(
        default_factory=list,
        max_length=3,
        description="1 to 3 targeted clarifying questions if is_clear is False.",
    )
    note: str = Field(default="", description="Short rationale for clarity assessment.")


class ClarificationResolution(BaseModel):
    """Structured resolution merging user HITL answers into scout slots."""

    role: str | None = Field(default=None, description="Updated specific target role.")
    location: str | None = Field(default=None, description="Updated target location.")
    seniority: str | None = Field(default=None, description="Resolved seniority level.")
    work_mode: Literal["remote", "hybrid", "onsite"] | None = Field(
        default=None,
        description="Resolved work mode.",
    )
    currency: str | None = Field(default=None, description="Resolved currency code.")
    note: str = Field(default="", description="Summary of how answers were applied.")


def _is_generic_role(role: str | None) -> bool:
    """Return True if role is missing or too broad (e.g., 'Engineer')."""
    if not role:
        return True
    tokens = re.findall(r"[a-z]+", role.lower())
    if not tokens:
        return True
    non_seniority = [t for t in tokens if t not in {"senior", "sr", "junior", "jr", "mid", "staff", "lead"}]
    return len(non_seniority) == 1 and non_seniority[0] in _GENERIC_ROLES


def _build_default_questions(role: str | None, location: str | None, seniority: str | None) -> list[str]:
    """Generate 1-3 concise clarifying questions for missing or broad fields."""
    questions: list[str] = []
    if _is_generic_role(role):
        label = role or "role"
        questions.append(
            f"Which specific {label} specialization are you targeting (e.g., Software, Backend, Data, Mechanical, DevOps)?"
        )
    if not location:
        questions.append("Which target city, state, or country should we scout?")
    if not seniority:
        questions.append("What seniority level and work mode (e.g., mid/senior, remote/hybrid/onsite) do you prefer?")
    return questions[:3]


def _heuristic_intake(raw_request: str) -> IntakeExtraction:
    """Fallback deterministic parser used if the LLM call fails."""
    text = raw_request.strip()
    seniority_match = _SENIORITY_PATTERN.search(text)
    seniority = seniority_match.group(1).lower().rstrip(".") if seniority_match else None

    work_mode: Literal["remote", "hybrid", "onsite"] | None = None
    mode_match = _WORK_MODE_PATTERN.search(text)
    if mode_match:
        token = mode_match.group(1).lower()
        work_mode = "onsite" if token in {"onsite", "on-site", "in-office"} else token  # type: ignore[assignment]

    parts = [p.strip() for p in re.split(r"[,|\n]+", text) if p.strip()]
    role = parts[0] if parts else None
    location = parts[1] if len(parts) > 1 else None
    if not location:
        in_match = re.search(r"\b(?:in|at|for)\s+([A-Za-z\s]{2,40})$", text, re.IGNORECASE)
        if in_match:
            location = in_match.group(1).strip()
            role = text[: in_match.start()].strip() or role

    _, currency = resolve_country_and_currency(location)
    clear = bool(role and location and not _is_generic_role(role))
    questions = [] if clear else _build_default_questions(role, location, seniority)

    return IntakeExtraction(
        role=role,
        location=location,
        seniority=seniority,
        work_mode=work_mode,
        currency=currency,
        is_clear=clear,
        clarifying_questions=questions,
        note="Parsed via deterministic fallback.",
    )


def _apply_intake_guardrails(parsed: IntakeExtraction) -> IntakeExtraction:
    """Normalize intake slots and enforce clarity rules consistently."""
    role = parsed.role.strip() if parsed.role else None
    location = parsed.location.strip() if parsed.location else None
    seniority = parsed.seniority.strip() if parsed.seniority else None
    _, inferred_currency = resolve_country_and_currency(location)
    currency = (parsed.currency or inferred_currency).upper()

    needs_clarification = (
        not parsed.is_clear
        or not role
        or not location
        or _is_generic_role(role)
    )

    if needs_clarification:
        questions = [q.strip() for q in parsed.clarifying_questions if q.strip()][:3]
        if not questions:
            questions = _build_default_questions(role, location, seniority)
        return IntakeExtraction(
            role=role,
            location=location,
            seniority=seniority,
            work_mode=parsed.work_mode,
            currency=currency,
            is_clear=False,
            clarifying_questions=questions,
            note=parsed.note,
        )

    return IntakeExtraction(
        role=role,
        location=location,
        seniority=seniority,
        work_mode=parsed.work_mode,
        currency=currency,
        is_clear=True,
        clarifying_questions=[],
        note=parsed.note,
    )


def make_intake_node(llm_factory: Callable[[], BaseChatModel] = get_chat_model):
    """Build the intake node that extracts slots and assesses ambiguity."""

    def intake_node(state: ScoutState) -> dict[str, Any]:
        raw_request = state["raw_request"].strip()
        note_prefix = "Intake parsed"

        try:
            llm = llm_factory()
            structured_llm = llm.with_structured_output(IntakeExtraction)
            system_prompt = (
                "You are an intake parser for a Talent Market Scout Agent.\n"
                "Extract role, location, seniority, work_mode, and currency from the user's request.\n"
                "Set is_clear=True ONLY when BOTH a specific job role/function (e.g., 'Data Analyst', "
                "'Senior Backend Engineer', 'Product Manager') AND a target location (city, state, or country) "
                "are clear.\n"
                "Set is_clear=False when the role is overly broad/generic (e.g., 'Engineer', 'Developer', "
                "'Manager' without specialty) or when role or location is missing, and provide 1 to 3 "
                "concise, targeted clarifying questions."
            )
            extracted = structured_llm.invoke(
                [
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=raw_request),
                ]
            )
            if not isinstance(extracted, IntakeExtraction):
                extracted = IntakeExtraction.model_validate(extracted)
        except Exception as exc:
            extracted = _heuristic_intake(raw_request)
            note_prefix = f"Intake LLM fallback ({exc.__class__.__name__})"

        validated = _apply_intake_guardrails(extracted)
        status_label = (
            "request is clear; skipping clarification"
            if validated.is_clear
            else f"ambiguous request; generated {len(validated.clarifying_questions)} clarifying question(s)"
        )

        return {
            "role": validated.role,
            "location": validated.location,
            "seniority": validated.seniority,
            "work_mode": validated.work_mode,
            "currency": validated.currency,
            "is_clear": validated.is_clear,
            "clarifying_questions": validated.clarifying_questions,
            "run_notes": [f"{note_prefix}: {status_label}."],
        }

    return intake_node


def _normalize_resume_payload(raw_answer: Any) -> str:
    """Convert any Command(resume=...) payload into a clean answer string."""
    if isinstance(raw_answer, str):
        return raw_answer.strip()
    if isinstance(raw_answer, dict):
        if "answers" in raw_answer:
            return str(raw_answer["answers"]).strip()
        return json.dumps(raw_answer, ensure_ascii=False)
    if isinstance(raw_answer, list):
        return "; ".join(str(item).strip() for item in raw_answer if str(item).strip())
    return str(raw_answer or "").strip()


def _fallback_merge_answers(state: ScoutState, answer_text: str) -> ClarificationResolution:
    """Deterministically merge user answers when LLM clarification merge is unavailable."""
    role = state.get("role")
    location = state.get("location")
    seniority = state.get("seniority")
    work_mode = state.get("work_mode")

    lowered = answer_text.lower()
    vague_tokens = {"", "any", "anything", "skip", "no preference", "whatever", "idk", "not sure"}

    if lowered in vague_tokens:
        resolved_role = "Software Engineer" if _is_generic_role(role) else (role or "Software Engineer")
        resolved_location = location or "United States"
        _, currency = resolve_country_and_currency(resolved_location)
        return ClarificationResolution(
            role=resolved_role,
            location=resolved_location,
            seniority=seniority,
            work_mode=work_mode,  # type: ignore[arg-type]
            currency=currency,
            note="Applied sensible defaults for vague follow-up answer.",
        )

    seniority_match = _SENIORITY_PATTERN.search(answer_text)
    if seniority_match and not seniority:
        seniority = seniority_match.group(1).lower().rstrip(".")

    mode_match = _WORK_MODE_PATTERN.search(answer_text)
    if mode_match and not work_mode:
        token = mode_match.group(1).lower()
        work_mode = "onsite" if token in {"onsite", "on-site", "in-office"} else token

    if _is_generic_role(role):
        cleaned_fragment = _WORK_MODE_PATTERN.sub("", _SENIORITY_PATTERN.sub("", answer_text)).strip(" ,.;")
        if cleaned_fragment:
            if role and role.lower() not in cleaned_fragment.lower():
                role = f"{cleaned_fragment} {role}".strip()
            else:
                role = cleaned_fragment

    resolved_location = location or "United States"
    _, currency = resolve_country_and_currency(resolved_location)
    return ClarificationResolution(
        role=role or "Software Engineer",
        location=resolved_location,
        seniority=seniority,
        work_mode=work_mode,  # type: ignore[arg-type]
        currency=currency,
        note="Merged follow-up answers via deterministic fallback.",
    )


def make_clarify_node(llm_factory: Callable[[], BaseChatModel] = get_chat_model):
    """Build the HITL clarify node that pauses via interrupt() and merges answers."""

    def clarify_node(state: ScoutState) -> dict[str, Any]:
        questions = state.get("clarifying_questions") or _build_default_questions(
            state.get("role"), state.get("location"), state.get("seniority")
        )
        raw_answer = interrupt(
            {
                "questions": questions,
                "raw_request": state["raw_request"],
            }
        )
        answer_text = _normalize_resume_payload(raw_answer)

        try:
            llm = llm_factory()
            structured_llm = llm.with_structured_output(ClarificationResolution)
            system_prompt = (
                "You are resolving clarifying answers for a Talent Market Scout Agent.\n"
                "Merge the user's answers with the existing extracted fields into a clean target role, "
                "location, seniority, work_mode, and currency.\n"
                "If the user's follow-up is vague (e.g., 'any', 'not sure', 'skip'), choose a sensible, "
                "practical default (such as 'Software Engineer' when 'Engineer' was generic) and mention it in note."
            )
            prompt_payload = {
                "raw_request": state["raw_request"],
                "existing": {
                    "role": state.get("role"),
                    "location": state.get("location"),
                    "seniority": state.get("seniority"),
                    "work_mode": state.get("work_mode"),
                    "currency": state.get("currency"),
                },
                "questions": questions,
                "user_answers": answer_text,
            }
            resolved = structured_llm.invoke(
                [
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=json.dumps(prompt_payload, ensure_ascii=False)),
                ]
            )
            if not isinstance(resolved, ClarificationResolution):
                resolved = ClarificationResolution.model_validate(resolved)
        except Exception:
            resolved = _fallback_merge_answers(state, answer_text)

        final_role = (resolved.role or state.get("role") or "Software Engineer").strip()
        if _is_generic_role(final_role):
            final_role = "Software Engineer"
        final_location = (resolved.location or state.get("location") or "United States").strip()
        _, inferred_currency = resolve_country_and_currency(final_location)
        final_currency = (resolved.currency or state.get("currency") or inferred_currency).upper()

        return {
            "role": final_role,
            "location": final_location,
            "seniority": resolved.seniority or state.get("seniority"),
            "work_mode": resolved.work_mode or state.get("work_mode"),
            "currency": final_currency,
            "user_answers": answer_text,
            "is_clear": True,
            "run_notes": [
                f"HITL clarification resolved ({final_role} in {final_location}): {resolved.note or 'updated scope.'}"
            ],
        }

    return clarify_node


def plan_search_node(state: ScoutState) -> dict[str, Any]:
    """Construct a structured Adzuna search plan from the clarified scout state."""
    role = (state.get("role") or "Software Engineer").strip()
    location = (state.get("location") or "").strip()
    seniority = (state.get("seniority") or "").strip()

    primary_query = role
    if seniority and seniority.lower() not in role.lower():
        primary_query = f"{seniority} {role}".strip()

    variants: list[str] = [primary_query]
    if role.lower() != primary_query.lower():
        variants.append(role)

    country, inferred_currency = resolve_country_and_currency(location)
    currency = state.get("currency") or inferred_currency

    search_plan: dict[str, Any] = {
        "primary_query": primary_query,
        "title_variants": variants,
        "location": location,
        "country": country,
        "currency": currency,
        "work_mode": state.get("work_mode"),
        "date_window_days": 30,
        "target_count": 50,
        "results_per_page": 50,
        "pages": [1],
    }

    return {
        "currency": currency,
        "search_plan": search_plan,
        "run_notes": [
            f"Search plan created: query='{primary_query}', location='{location or 'any'}', "
            f"country='{country}', window=30d."
        ],
    }


def make_fetch_postings_node(llm_factory: Callable[[], BaseChatModel] = get_chat_model):
    """Build the fetch node that binds search_adzuna_jobs to the LLM and deduplicates results."""

    def fetch_postings_node(state: ScoutState) -> dict[str, Any]:
        plan = state.get("search_plan") or {}
        primary_query = str(plan.get("primary_query") or state.get("role") or "Software Engineer")
        location = str(plan.get("location") or state.get("location") or "")
        country = str(plan.get("country") or "us")
        results_per_page = int(plan.get("results_per_page") or 50)
        max_days_old = plan.get("date_window_days", 30)
        pages = list(plan.get("pages") or [1])

        tool_invocations: list[dict[str, Any]] = []
        notes: list[str] = []

        try:
            llm = llm_factory()
            llm_with_tools = llm.bind_tools([search_adzuna_jobs])
            tool_prompt = (
                "Call the `search_adzuna_jobs` tool using the provided search plan. "
                "Do not invent parameters outside the plan.\n"
                f"Search plan: {json.dumps(plan, ensure_ascii=False)}"
            )
            ai_message = llm_with_tools.invoke(
                [
                    SystemMessage(content="Execute the talent market search plan by calling search_adzuna_jobs."),
                    HumanMessage(content=tool_prompt),
                ]
            )
            raw_tool_calls = getattr(ai_message, "tool_calls", None) or []
            for call in raw_tool_calls[:2]:
                if call.get("name") == "search_adzuna_jobs" and isinstance(call.get("args"), dict):
                    args = dict(call["args"])
                    args.setdefault("role", primary_query)
                    args.setdefault("location", location)
                    args["country"] = country
                    args["results_per_page"] = min(int(args.get("results_per_page", results_per_page)), 50)
                    args.setdefault("max_days_old", max_days_old)
                    tool_invocations.append(args)
        except Exception as exc:
            notes.append(f"Tool-calling LLM fallback ({exc.__class__.__name__}): using search_plan directly.")

        if not tool_invocations:
            if not notes:
                notes.append("Model returned no tool calls; executing search_plan deterministically.")
            for page in pages[:2]:
                tool_invocations.append(
                    {
                        "role": primary_query,
                        "location": location,
                        "country": country,
                        "page": int(page),
                        "results_per_page": min(results_per_page, 50),
                        "max_days_old": max_days_old,
                    }
                )

        fetched_batch: list[dict[str, Any]] = []
        for args in tool_invocations:
            result = search_adzuna_jobs.invoke(args)
            if isinstance(result, dict):
                if result.get("ok"):
                    batch_items = result.get("results") or []
                    fetched_batch.extend(batch_items)
                    notes.append(
                        f"Adzuna fetch (query='{args.get('role')}', country='{args.get('country')}', "
                        f"page={args.get('page', 1)}): retrieved {len(batch_items)} posting(s)."
                    )
                else:
                    notes.append(
                        f"Adzuna fetch warning (query='{args.get('role')}', page={args.get('page', 1)}): "
                        f"{result.get('error') or 'unknown error'}"
                    )

        combined_raw = list(state.get("raw_postings") or []) + fetched_batch
        deduped, removed_count = deduplicate_postings(combined_raw)
        notes.append(
            f"Deduplication summary: raw={len(combined_raw)}, deduped={len(deduped)}, "
            f"duplicates_removed={removed_count}."
        )

        return {
            "raw_postings": combined_raw,
            "deduped_postings": deduped,
            "run_notes": notes,
        }

    return fetch_postings_node


def broaden_search_node(state: ScoutState) -> dict[str, Any]:
    """Broaden search parameters on sparse results, capped at retry_count <= 2."""
    current_retry = int(state.get("retry_count") or 0)
    next_retry = min(current_retry + 1, 2)
    plan = dict(state.get("search_plan") or {})
    base_role = (state.get("role") or plan.get("primary_query") or "Software Engineer").strip()

    if next_retry == 1:
        # Step 1 broadening: drop seniority prefix and expand window + page 2
        stripped_role = _SENIORITY_PATTERN.sub("", base_role).strip() or base_role
        plan["primary_query"] = stripped_role
        plan["date_window_days"] = 60
        plan["pages"] = [1, 2]
        reason = f"Dropped strict seniority filter -> query='{stripped_role}', window=60d, pages=[1, 2]."
    else:
        # Step 2 broadening: widen location radius/scope and expand window to 90 days
        prev_location = str(plan.get("location") or "")
        widened_location = ""
        if "," in prev_location:
            widened_location = prev_location.split(",")[-1].strip()
        plan["location"] = widened_location
        plan["date_window_days"] = 90
        plan["pages"] = [1]
        reason = (
            f"Widened location filter ('{prev_location or 'any'}' -> '{widened_location or 'country-wide'}') "
            "and window=90d."
        )

    return {
        "retry_count": next_retry,
        "search_plan": plan,
        "run_notes": [f"Broadening search (retry {next_retry}/2): {reason}"],
    }


def make_analyze_market_node(llm_factory: Callable[[], BaseChatModel] = get_chat_model):
    """Build the node that runs deterministic demand, salary, skill, and batch analytics."""

    def analyze_market_node(state: ScoutState) -> dict[str, Any]:
        deduped = list(state.get("deduped_postings") or [])
        currency = (state.get("currency") or "USD").upper()
        summary_bundle = build_analytics_summary(
            deduped,
            target_currency=currency,
            llm_factory=llm_factory,
        )
        batch_analyses = list(summary_bundle.pop("batch_analyses", []))

        demand = summary_bundle["demand"]
        comp = summary_bundle["compensation"]
        skills = summary_bundle["skills"]
        conf = summary_bundle["confidence"]

        notes: list[str] = []
        if skills.get("was_batched"):
            notes.append(
                f"Large result set ({demand['total_postings']} postings > 200): "
                f"processed in {skills['batch_count']} batch(es) of up to 45 postings."
            )
        notes.extend(comp.get("assumptions") or [])
        notes.append(
            f"Deterministic analytics: {demand['total_postings']} deduped postings, "
            f"{comp['disclosure_pct']}% pay disclosure ({comp['disclosed_count']}/{demand['total_postings']}), "
            f"median={comp['median'] if comp['median'] is not None else 'N/A'}, "
            f"overall_confidence={conf['overall']}."
        )

        return {
            "batch_analyses": batch_analyses,
            "analytics_summary": summary_bundle,
            "run_notes": notes,
        }

    return analyze_market_node


def _dedupe_notes(notes: list[str]) -> list[str]:
    """Preserve note order while removing exact duplicates."""
    seen: set[str] = set()
    ordered: list[str] = []
    for note in notes:
        cleaned = note.strip()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            ordered.append(cleaned)
    return ordered


def _build_consolidated_run_notes(state: ScoutState) -> list[str]:
    """Assemble transparent audit notes from prior steps, HITL Q&A, and batch metadata."""
    notes = list(state.get("run_notes") or [])
    questions = list(state.get("clarifying_questions") or [])
    answers = state.get("user_answers")
    if questions and answers:
        notes.append(f"Clarifying questions asked ({len(questions)}): {' | '.join(questions)} -> Answer: {answers}")
    return _dedupe_notes(notes)


def _infer_hiring_outlook(deduped_count: int, disclosure_rate: float) -> tuple[HiringOutlookStatus, str]:
    """Determine grounded hiring outlook status and rationale from observed signals."""
    if deduped_count == 0:
        return (
            "Hard to fill",
            "Zero active postings matched after search broadening; talent pool or title alignment is very narrow.",
        )
    if deduped_count >= 25 and disclosure_rate >= 0.30:
        return (
            "Favourable",
            f"Active supply signal with {deduped_count} deduplicated postings and {round(disclosure_rate * 100, 1)}% pay transparency.",
        )
    if deduped_count >= 12:
        return (
            "Competitive",
            f"Moderate market activity ({deduped_count} deduplicated postings) where clear compensation and core skills help win candidates.",
        )
    return (
        "Hard to fill",
        f"Limited posting volume ({deduped_count} deduplicated postings) indicates a thinner or specialized talent market.",
    )


def _build_deterministic_brief(
    state: ScoutState,
    analytics: dict[str, Any],
    consolidated_notes: list[str],
) -> MarketBrief:
    """Construct a fully grounded fallback MarketBrief without inventing numbers."""
    role = (state.get("role") or "Target Role").strip()
    location = (state.get("location") or "Target Market").strip()
    demand = analytics.get("demand") or {}
    comp = analytics.get("compensation") or {}
    skills_block = analytics.get("skills") or {}
    conf = analytics.get("confidence") or {}

    total_postings = int(demand.get("total_postings") or 0)
    top_employers = list(demand.get("top_employers") or [])
    top_skills_list = list(skills_block.get("top_skills") or [])
    overall_conf = conf.get("overall", "Low")
    vol_conf = conf.get("volume", "Low")
    comp_conf = conf.get("compensation", "Low")

    if total_postings == 0:
        return MarketBrief(
            summary=(
                f"No active job postings were found for {role} in {location} across the searched Adzuna windows. "
                "Broaden the role title or expand the geographic scope before finalizing hiring targets."
            ),
            insights=[
                BriefInsight(
                    finding=f"Zero matching postings were returned for '{role}' in '{location}' after bounded search retries.",
                    confidence="Low",
                    posting_count=0,
                )
            ],
            recommendations=BriefRecommendations(
                suggested_title=role,
                salary_band="Insufficient disclosed salary data",
                top_skills=[],
            ),
            hiring_outlook=HiringOutlook(
                status="Hard to fill",
                reason="Zero matching postings retrieved after broadening retries; widen title or location criteria.",
            ),
            run_notes=consolidated_notes,
        )

    insights: list[BriefInsight] = [
        BriefInsight(
            finding=f"Observed {total_postings} deduplicated postings for {role} in {location} "
            f"({demand.get('recency', {}).get('last_7d', 0)} posted within 7 days).",
            confidence=vol_conf,
            posting_count=total_postings,
        )
    ]

    if top_employers:
        employer_summary = ", ".join(f"{e['company']} ({e['count']})" for e in top_employers[:3])
        insights.append(
            BriefInsight(
                finding=f"Top hiring employers in the sample include {employer_summary}.",
                confidence=vol_conf,
                posting_count=sum(int(e["count"]) for e in top_employers[:3]),
            )
        )

    disclosed_count = int(comp.get("disclosed_count") or 0)
    if disclosed_count > 0:
        insights.append(
            BriefInsight(
                finding=(
                    f"Pay was disclosed in {disclosed_count}/{total_postings} postings "
                    f"({comp.get('disclosure_pct', 0.0)}%), with an annual band of {comp.get('salary_band_text')}."
                ),
                confidence=comp_conf,
                posting_count=disclosed_count,
            )
        )
    else:
        insights.append(
            BriefInsight(
                finding="None of the fetched postings disclosed numeric salary ranges; compensation benchmarks are omitted.",
                confidence="Low",
                posting_count=total_postings,
            )
        )

    if top_skills_list:
        skill_desc = ", ".join(f"{s['skill']} ({s['posting_count']})" for s in top_skills_list[:5])
        insights.append(
            BriefInsight(
                finding=f"Most frequently requested skills across postings: {skill_desc}.",
                confidence=overall_conf,
                posting_count=int(top_skills_list[0]["posting_count"]),
            )
        )

    outlook_status, outlook_reason = _infer_hiring_outlook(total_postings, float(comp.get("disclosure_rate") or 0.0))
    return MarketBrief(
        summary=(
            f"Analyzed {total_postings} deduplicated postings for {role} in {location}. "
            f"Pay disclosure stands at {comp.get('disclosure_pct', 0.0)}%, and overall signal confidence is {overall_conf}."
        ),
        insights=insights,
        recommendations=BriefRecommendations(
            suggested_title=role,
            salary_band=str(comp.get("salary_band_text") or "Insufficient disclosed salary data"),
            top_skills=[str(s["skill"]) for s in top_skills_list[:8]],
        ),
        hiring_outlook=HiringOutlook(status=outlook_status, reason=outlook_reason),
        run_notes=consolidated_notes,
    )


def make_write_brief_node(llm_factory: Callable[[], BaseChatModel] = get_chat_model):
    """Build the node that generates a grounded, Pydantic-validated MarketBrief and Markdown output."""

    def write_brief_node(state: ScoutState) -> dict[str, Any]:
        analytics = state.get("analytics_summary") or {}
        deduped_count = len(state.get("deduped_postings") or [])
        consolidated_notes = _build_consolidated_run_notes(state)
        extra_notes: list[str] = []

        if deduped_count == 0:
            brief = _build_deterministic_brief(state, analytics, consolidated_notes)
            markdown = render_brief_markdown(brief)
            return {
                "market_brief": brief.model_dump(),
                "market_brief_markdown": markdown,
                "run_notes": ["Brief generation: returned Low-confidence empty-result MarketBrief."],
            }

        role = (state.get("role") or "Target Role").strip()
        location = (state.get("location") or "Target Market").strip()
        comp = analytics.get("compensation") or {}
        skills_block = analytics.get("skills") or {}
        conf = analytics.get("confidence") or {}
        top_skill_names = [str(s["skill"]) for s in (skills_block.get("top_skills") or [])[:8]]

        grounding_payload = {
            "role": role,
            "location": location,
            "seniority": state.get("seniority"),
            "work_mode": state.get("work_mode"),
            "currency": state.get("currency"),
            "analytics": analytics,
            "run_notes": consolidated_notes,
        }
        system_prompt = (
            "You are a Talent Market Intelligence writer producing a strict Pydantic MarketBrief.\n"
            "STRICT GROUNDING RULES:\n"
            "1. Use ONLY numbers, employer names, salary bands, and skill counts present in the provided JSON.\n"
            "2. NEVER invent salaries, posting counts, or employers.\n"
            "3. Keep summary to 2-3 crisp sentences covering role, location, volume, and compensation signal.\n"
            "4. Tag each insight's confidence using the provided confidence profile "
            f"(overall={conf.get('overall', 'Low')}, volume={conf.get('volume', 'Low')}, "
            f"compensation={conf.get('compensation', 'Low')}) and exact backing posting_count <= {deduped_count}.\n"
            "5. If disclosed_count == 0, set salary_band to 'Insufficient disclosed salary data'.\n"
            "6. Provide a one-line hiring_outlook reason."
        )

        brief: MarketBrief | None = None
        last_error: str | None = None

        for attempt in range(2):
            try:
                llm = llm_factory()
                structured_llm = llm.with_structured_output(MarketBrief)
                candidate = structured_llm.invoke(
                    [
                        SystemMessage(content=system_prompt),
                        HumanMessage(content=json.dumps(grounding_payload, ensure_ascii=False)),
                    ]
                )
                brief = candidate if isinstance(candidate, MarketBrief) else MarketBrief.model_validate(candidate)
                break
            except Exception as exc:
                last_error = exc.__class__.__name__

        if brief is None:
            fallback_note = f"Brief LLM fallback ({last_error or 'error'}): generated deterministic grounded brief."
            extra_notes.append(fallback_note)
            brief = _build_deterministic_brief(state, analytics, _dedupe_notes(consolidated_notes + extra_notes))
        else:
            # Grounding post-checks: prevent hallucinated counts, salaries, or missing audit notes.
            clamped_insights: list[BriefInsight] = []
            for item in brief.insights:
                clamped_count = max(0, min(item.posting_count, deduped_count))
                clamped_insights.append(
                    BriefInsight(
                        finding=item.finding,
                        confidence=item.confidence,
                        posting_count=clamped_count,
                    )
                )
            if not clamped_insights:
                clamped_insights = _build_deterministic_brief(state, analytics, consolidated_notes).insights

            salary_band = brief.recommendations.salary_band
            if int(comp.get("disclosed_count") or 0) == 0:
                salary_band = "Insufficient disclosed salary data"

            resolved_skills = brief.recommendations.top_skills or top_skill_names
            brief = MarketBrief(
                summary=brief.summary,
                insights=clamped_insights,
                recommendations=BriefRecommendations(
                    suggested_title=brief.recommendations.suggested_title or role,
                    salary_band=salary_band,
                    top_skills=resolved_skills,
                ),
                hiring_outlook=brief.hiring_outlook,
                run_notes=_dedupe_notes(consolidated_notes + list(brief.run_notes or [])),
            )
            extra_notes.append("Brief generation: validated structured MarketBrief and rendered Markdown.")

        markdown = render_brief_markdown(brief)
        return {
            "market_brief": brief.model_dump(),
            "market_brief_markdown": markdown,
            "run_notes": extra_notes,
        }

    return write_brief_node
