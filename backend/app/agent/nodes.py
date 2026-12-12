import json
import re
from typing import Any, Callable, Literal

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.types import interrupt
from pydantic import BaseModel, Field

from app.agent.state import ScoutState
from app.agent.tools import (
    deduplicate_postings,
    resolve_country_and_currency,
    search_adzuna_jobs,
)
from app.core.llm import get_chat_model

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
