import json
import math
import re
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Callable

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from app.schemas.brief import ConfidenceLevel

# Static FX rates relative to 1 USD for deterministic cross-currency normalization.
_USD_EXCHANGE_RATES: dict[str, float] = {
    "USD": 1.0,
    "INR": 84.0,
    "GBP": 0.79,
    "EUR": 0.92,
    "CAD": 1.37,
    "AUD": 1.52,
    "SGD": 1.34,
}

_CANONICAL_SKILL_ALIASES: dict[str, tuple[str, ...]] = {
    "PostgreSQL": ("postgresql", "postgres", "psql"),
    "MySQL": ("mysql",),
    "SQL": ("sql", "t-sql", "pl/sql", "plsql"),
    "Python": ("python", "python3"),
    "JavaScript": ("javascript", "js"),
    "TypeScript": ("typescript", "ts"),
    "React": ("react", "react.js", "reactjs"),
    "Next.js": ("next.js", "nextjs"),
    "Node.js": ("node.js", "nodejs"),
    "Java": ("java",),
    "Go": ("golang",),
    "C++": ("c++",),
    "C#": ("c#",),
    "AWS": ("aws", "amazon web services"),
    "Google Cloud": ("gcp", "google cloud", "google cloud platform"),
    "Azure": ("azure", "microsoft azure"),
    "Kubernetes": ("kubernetes", "k8s"),
    "Docker": ("docker",),
    "Terraform": ("terraform",),
    "Apache Spark": ("apache spark", "pyspark", "spark"),
    "Kafka": ("kafka", "apache kafka"),
    "Airflow": ("airflow", "apache airflow"),
    "dbt": ("dbt",),
    "Snowflake": ("snowflake",),
    "BigQuery": ("bigquery", "big query"),
    "Tableau": ("tableau",),
    "Power BI": ("power bi", "powerbi"),
    "Looker": ("looker",),
    "Excel": ("excel", "ms excel", "microsoft excel"),
    "Pandas": ("pandas",),
    "NumPy": ("numpy",),
    "Scikit-learn": ("scikit-learn", "sklearn"),
    "PyTorch": ("pytorch",),
    "TensorFlow": ("tensorflow",),
    "LangGraph": ("langgraph",),
    "LangChain": ("langchain",),
    "FastAPI": ("fastapi",),
    "Django": ("django",),
    "Flask": ("flask",),
    "Spring Boot": ("spring boot", "springboot"),
    "GraphQL": ("graphql",),
    "REST API": ("rest api", "restful api", "rest apis"),
    "Git": ("git",),
    "CI/CD": ("ci/cd", "cicd"),
    "Linux": ("linux",),
    "Redis": ("redis",),
    "MongoDB": ("mongodb", "mongo"),
    "Snowpark": ("snowpark",),
    "ETL": ("etl",),
    "Data Modeling": ("data modeling", "data modelling"),
    "Machine Learning": ("machine learning",),
    "Statistics": ("statistics", "statistical analysis"),
}


def _compile_alias_patterns() -> dict[str, list[re.Pattern[str]]]:
    """Compile boundary-safe regex matchers for canonical skill extraction."""
    compiled: dict[str, list[re.Pattern[str]]] = {}
    for canonical, aliases in _CANONICAL_SKILL_ALIASES.items():
        patterns: list[re.Pattern[str]] = []
        for alias in aliases:
            escaped = re.escape(alias.lower())
            patterns.append(re.compile(rf"(?<![a-z0-9]){escaped}(?![a-z0-9])", re.IGNORECASE))
        compiled[canonical] = patterns
    return compiled


_COMPILED_SKILL_PATTERNS = _compile_alias_patterns()
_ALIAS_LOOKUP: dict[str, str] = {
    alias.lower(): canonical
    for canonical, aliases in _CANONICAL_SKILL_ALIASES.items()
    for alias in aliases
}
for _canon in _CANONICAL_SKILL_ALIASES:
    _ALIAS_LOOKUP[_canon.lower()] = _canon

_HOURLY_CUE = re.compile(r"\b(per\s*hour|hourly|/hr|/hour|hr)\b", re.IGNORECASE)
_DAILY_CUE = re.compile(r"\b(per\s*day|daily|/day)\b", re.IGNORECASE)
_MONTHLY_CUE = re.compile(r"\b(per\s*month|monthly|/month|/mo)\b", re.IGNORECASE)
_ANNUAL_CUE = re.compile(r"\b(per\s*annum|annual|annually|/yr|/year|p\.a\.|lpa)\b", re.IGNORECASE)


class _BatchPostingSkills(BaseModel):
    posting_index: int
    skills: list[str] = Field(default_factory=list)


class _BatchExtractionOutput(BaseModel):
    items: list[_BatchPostingSkills] = Field(default_factory=list)


def canonicalize_skill(raw_skill: str) -> str:
    """Map known spelling/alias variants to their canonical skill name."""
    cleaned = re.sub(r"\s+", " ", raw_skill.strip())
    if not cleaned:
        return ""
    mapped = _ALIAS_LOOKUP.get(cleaned.lower())
    if mapped:
        return mapped
    return cleaned


def extract_canonical_skills_from_posting(posting: dict[str, Any]) -> set[str]:
    """Extract canonical skills from a single posting, deduplicated per posting."""
    text = " ".join(
        [
            str(posting.get("title") or ""),
            str(posting.get("description") or ""),
            str(posting.get("category") or ""),
        ]
    )
    found: set[str] = set()

    for canonical, patterns in _COMPILED_SKILL_PATTERNS.items():
        if any(pattern.search(text) for pattern in patterns):
            found.add(canonical)

    explicit_skills = posting.get("skills")
    if isinstance(explicit_skills, list):
        for raw in explicit_skills:
            canon = canonicalize_skill(str(raw))
            if canon:
                found.add(canon)

    return found


def compute_demand_metrics(
    postings: list[dict[str, Any]],
    *,
    reference_now: datetime | None = None,
) -> dict[str, Any]:
    """Compute exact posting volume, recency distribution, and top hiring employers."""
    now = reference_now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    last_24h = 0
    last_7d = 0
    last_30d = 0
    older_than_30d = 0
    unknown_date = 0
    employer_counts: Counter[str] = Counter()

    for posting in postings:
        company = str(posting.get("company") or "").strip()
        if company:
            employer_counts[company] += 1

        created_raw = posting.get("created")
        if not created_raw:
            unknown_date += 1
            continue

        try:
            created_dt = datetime.fromisoformat(str(created_raw).strip().replace("Z", "+00:00"))
            if created_dt.tzinfo is None:
                created_dt = created_dt.replace(tzinfo=timezone.utc)
            age_days = max(0.0, (now - created_dt).total_seconds() / 86400.0)
            if age_days <= 1.0:
                last_24h += 1
            if age_days <= 7.0:
                last_7d += 1
            if age_days <= 30.0:
                last_30d += 1
            if age_days > 30.0:
                older_than_30d += 1
        except ValueError:
            unknown_date += 1

    sorted_employers = sorted(employer_counts.items(), key=lambda kv: (-kv[1], kv[0].lower()))
    top_employers = [{"company": name, "count": count} for name, count in sorted_employers[:5]]

    return {
        "total_postings": len(postings),
        "recency": {
            "last_24h": last_24h,
            "last_7d": last_7d,
            "last_30d": last_30d,
            "older_than_30d": older_than_30d,
            "unknown_date": unknown_date,
        },
        "unique_employers": len(employer_counts),
        "top_employers": top_employers,
    }


def _to_float(value: Any) -> float | None:
    """Safely parse a numeric salary bound."""
    if value is None or isinstance(value, bool):
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(parsed) or parsed <= 0:
        return None
    return parsed


def _detect_pay_period(posting: dict[str, Any], representative_value: float, currency: str) -> str:
    """Determine pay period from explicit metadata, text cues, or magnitude guard."""
    explicit_period = str(posting.get("pay_period") or posting.get("salary_period") or "").strip().lower()
    if explicit_period in {"hourly", "hour"}:
        return "hourly"
    if explicit_period in {"daily", "day"}:
        return "daily"
    if explicit_period in {"monthly", "month"}:
        return "monthly"
    if explicit_period in {"annual", "annually", "yearly", "year"}:
        return "annual"

    text = f"{posting.get('title') or ''} {posting.get('description') or ''}"
    usd_equiv = representative_value / _USD_EXCHANGE_RATES.get(currency, 1.0)

    if _HOURLY_CUE.search(text) and usd_equiv < 500:
        return "hourly"
    if _DAILY_CUE.search(text) and usd_equiv < 2500:
        return "daily"
    if _MONTHLY_CUE.search(text) and usd_equiv < 35000:
        return "monthly"
    if _ANNUAL_CUE.search(text):
        return "annual"

    # Magnitude guard when metadata omits pay_period on clearly hourly rates.
    if usd_equiv < 500:
        return "hourly"
    return "annual"


def _convert_currency(amount: float, source_currency: str, target_currency: str) -> float | None:
    """Convert amount between supported currencies using static FX rates."""
    src = source_currency.upper().strip() or target_currency
    dst = target_currency.upper().strip() or "USD"
    if src == dst:
        return amount
    src_rate = _USD_EXCHANGE_RATES.get(src)
    dst_rate = _USD_EXCHANGE_RATES.get(dst)
    if src_rate is None or dst_rate is None:
        return None
    return (amount / src_rate) * dst_rate


def _percentile(sorted_values: list[float], q: float) -> float | None:
    """Compute linear-interpolated percentile q (0.0-1.0) over sorted values."""
    n = len(sorted_values)
    if n == 0:
        return None
    if n == 1:
        return sorted_values[0]
    pos = (n - 1) * q
    lower = math.floor(pos)
    upper = math.ceil(pos)
    if lower == upper:
        return sorted_values[lower]
    fraction = pos - lower
    return sorted_values[lower] + (sorted_values[upper] - sorted_values[lower]) * fraction


def _format_money(amount: float, currency: str) -> str:
    """Format an annualized salary figure cleanly."""
    return f"{currency} {round(amount):,}"


def compute_compensation_metrics(
    postings: list[dict[str, Any]],
    *,
    target_currency: str = "USD",
) -> dict[str, Any]:
    """Normalize disclosed compensation into annual figures and compute median & Q1-Q3."""
    target_ccy = (target_currency or "USD").upper().strip()
    annual_values: list[float] = []
    undisclosed_count = 0
    filtered_invalid_count = 0
    hourly_converted = 0
    daily_converted = 0
    monthly_converted = 0
    fx_converted = 0
    predicted_count = 0

    for posting in postings:
        raw_min = _to_float(posting.get("salary_min"))
        raw_max = _to_float(posting.get("salary_max"))

        if raw_min is None and raw_max is None:
            undisclosed_count += 1
            continue

        if raw_min is not None and raw_max is not None:
            if raw_min > raw_max:
                raw_min, raw_max = raw_max, raw_min
            raw_point = (raw_min + raw_max) / 2.0
        else:
            raw_point = raw_min if raw_min is not None else raw_max  # type: ignore[assignment]

        post_ccy = str(posting.get("currency") or target_ccy).upper().strip()
        period = _detect_pay_period(posting, raw_point, post_ccy)

        multiplier = 1.0
        if period == "hourly":
            multiplier = 2080.0
            hourly_converted += 1
        elif period == "daily":
            multiplier = 260.0
            daily_converted += 1
        elif period == "monthly":
            multiplier = 12.0
            monthly_converted += 1

        annualized = raw_point * multiplier
        converted = _convert_currency(annualized, post_ccy, target_ccy)
        if converted is None:
            filtered_invalid_count += 1
            continue
        if post_ccy != target_ccy:
            fx_converted += 1

        usd_check = _convert_currency(converted, target_ccy, "USD") or 0.0
        if usd_check < 1000.0 or usd_check > 5_000_000.0:
            filtered_invalid_count += 1
            continue

        if str(posting.get("salary_is_predicted") or "0") == "1":
            predicted_count += 1

        annual_values.append(round(converted, 2))

    annual_values.sort()
    disclosed_count = len(annual_values)
    total_count = len(postings)
    disclosure_rate = round(disclosed_count / total_count, 4) if total_count > 0 else 0.0
    disclosure_pct = round(disclosure_rate * 100.0, 1)

    q1 = _percentile(annual_values, 0.25)
    median = _percentile(annual_values, 0.50)
    q3 = _percentile(annual_values, 0.75)

    q1_round = round(q1, 2) if q1 is not None else None
    median_round = round(median, 2) if median is not None else None
    q3_round = round(q3, 2) if q3 is not None else None
    min_val = round(annual_values[0], 2) if annual_values else None
    max_val = round(annual_values[-1], 2) if annual_values else None

    assumptions: list[str] = []
    if hourly_converted:
        assumptions.append(f"Annualized {hourly_converted} hourly posting(s) using 2,080 hours/year.")
    if daily_converted:
        assumptions.append(f"Annualized {daily_converted} daily posting(s) using 260 workdays/year.")
    if monthly_converted:
        assumptions.append(f"Annualized {monthly_converted} monthly posting(s) using 12 months/year.")
    if fx_converted:
        assumptions.append(f"Converted {fx_converted} posting(s) into {target_ccy} using reference FX rates.")
    if filtered_invalid_count:
        assumptions.append(f"Excluded {filtered_invalid_count} posting(s) with invalid or outlier pay data.")
    if predicted_count:
        assumptions.append(f"{predicted_count} disclosed salary record(s) flagged as Adzuna-predicted estimates.")

    if disclosed_count == 0 or median_round is None or q1_round is None or q3_round is None:
        salary_band_text = "Insufficient disclosed salary data"
        assumptions.append("No valid disclosed salaries found; salary band omitted rather than estimated.")
    elif disclosed_count < 3:
        salary_band_text = (
            f"{_format_money(q1_round, target_ccy)} – {_format_money(q3_round, target_ccy)} "
            f"(median: {_format_money(median_round, target_ccy)}; small sample n={disclosed_count})"
        )
        assumptions.append(f"Only {disclosed_count} posting(s) disclosed pay; treat percentile range cautiously.")
    else:
        salary_band_text = (
            f"{_format_money(q1_round, target_ccy)} – {_format_money(q3_round, target_ccy)} "
            f"(median: {_format_money(median_round, target_ccy)})"
        )

    return {
        "currency": target_ccy,
        "disclosed_count": disclosed_count,
        "undisclosed_count": undisclosed_count,
        "disclosure_rate": disclosure_rate,
        "disclosure_pct": disclosure_pct,
        "median": median_round,
        "q1": q1_round,
        "q3": q3_round,
        "min_annual": min_val,
        "max_annual": max_val,
        "sample_size": disclosed_count,
        "salary_band_text": salary_band_text,
        "assumptions": assumptions,
    }


def chunk_postings(postings: list[dict[str, Any]], batch_size: int = 45) -> list[list[dict[str, Any]]]:
    """Split postings into bounded batches (default 45 per batch)."""
    size = max(1, min(batch_size, 50))
    return [postings[idx : idx + size] for idx in range(0, len(postings), size)]


def _extract_batch_with_llm(
    batch: list[dict[str, Any]],
    llm: BaseChatModel,
) -> tuple[dict[int, set[str]], bool]:
    """Extract additional canonical skills from a bounded posting chunk using structured LLM output."""
    compact_items = [
        {
            "posting_index": idx,
            "title": str(item.get("title") or "")[:120],
            "description": str(item.get("description") or "")[:500],
        }
        for idx, item in enumerate(batch)
    ]
    prompt = (
        "Extract technical and domain skills mentioned in each job posting below. "
        "Return canonical skill names per posting_index without duplicating within a single posting.\n"
        f"Postings: {json.dumps(compact_items, ensure_ascii=False)}"
    )
    structured_llm = llm.with_structured_output(_BatchExtractionOutput)
    parsed = structured_llm.invoke(
        [
            SystemMessage(content="Extract concrete job skills per posting concisely."),
            HumanMessage(content=prompt),
        ]
    )
    if not isinstance(parsed, _BatchExtractionOutput):
        parsed = _BatchExtractionOutput.model_validate(parsed)

    extracted: dict[int, set[str]] = {}
    for entry in parsed.items:
        if 0 <= entry.posting_index < len(batch):
            skill_set = {canonicalize_skill(s) for s in entry.skills if canonicalize_skill(s)}
            extracted[entry.posting_index] = skill_set
    return extracted, True


def analyze_skills_with_batching(
    postings: list[dict[str, Any]],
    *,
    batch_threshold: int = 200,
    batch_size: int = 45,
    llm_factory: Callable[[], BaseChatModel] | None = None,
    top_n: int = 12,
) -> dict[str, Any]:
    """Count canonical skills once per posting, batching whenever postings exceed threshold."""
    total = len(postings)
    per_posting_sets: list[set[str]] = []
    batch_analyses: list[dict[str, Any]] = []

    if total > batch_threshold:
        batches = chunk_postings(postings, batch_size=batch_size)
        llm_instance: BaseChatModel | None = None
        if llm_factory is not None:
            try:
                llm_instance = llm_factory()
            except Exception:
                llm_instance = None

        for batch_idx, batch in enumerate(batches):
            llm_skills_map: dict[int, set[str]] = {}
            used_llm = False
            if llm_instance is not None:
                try:
                    llm_skills_map, used_llm = _extract_batch_with_llm(batch, llm_instance)
                except Exception:
                    llm_skills_map = {}
                    used_llm = False

            batch_skill_counter: Counter[str] = Counter()
            for item_idx, posting in enumerate(batch):
                combined_set = extract_canonical_skills_from_posting(posting) | llm_skills_map.get(item_idx, set())
                per_posting_sets.append(combined_set)
                for skill in combined_set:
                    batch_skill_counter[skill] += 1

            top_batch = [name for name, _ in sorted(batch_skill_counter.items(), key=lambda kv: (-kv[1], kv[0]))[:5]]
            batch_analyses.append(
                {
                    "batch_index": batch_idx,
                    "posting_count": len(batch),
                    "used_llm_extraction": used_llm,
                    "top_batch_skills": top_batch,
                }
            )
    else:
        for posting in postings:
            per_posting_sets.append(extract_canonical_skills_from_posting(posting))

    global_counts: Counter[str] = Counter()
    for skill_set in per_posting_sets:
        for skill in skill_set:
            global_counts[skill] += 1

    sorted_skills = sorted(global_counts.items(), key=lambda kv: (-kv[1], kv[0].lower()))
    top_skills = [
        {
            "skill": name,
            "posting_count": count,
            "share_pct": round((count / total) * 100.0, 1) if total > 0 else 0.0,
        }
        for name, count in sorted_skills[:top_n]
    ]

    return {
        "top_skills": top_skills,
        "unique_skills_detected": len(global_counts),
        "batch_analyses": batch_analyses,
        "was_batched": total > batch_threshold,
        "batch_count": len(batch_analyses),
    }


def determine_confidence_profile(deduped_count: int, disclosure_rate: float, disclosed_count: int) -> dict[str, Any]:
    """Assign explicit deterministic confidence tiers from posting-count and disclosure thresholds."""
    volume_confidence: ConfidenceLevel
    if deduped_count >= 25:
        volume_confidence = "High"
    elif deduped_count >= 8:
        volume_confidence = "Medium"
    else:
        volume_confidence = "Low"

    if deduped_count >= 25 and disclosure_rate >= 0.30:
        overall_confidence: ConfidenceLevel = "High"
    elif (8 <= deduped_count <= 24) or (deduped_count >= 25 and disclosure_rate < 0.30):
        overall_confidence = "Medium"
    else:
        overall_confidence = "Low"

    if disclosed_count >= 10 and disclosure_rate >= 0.30:
        compensation_confidence: ConfidenceLevel = "High"
    elif disclosed_count >= 3:
        compensation_confidence = "Medium"
    else:
        compensation_confidence = "Low"

    return {
        "overall": overall_confidence,
        "volume": volume_confidence,
        "compensation": compensation_confidence,
        "thresholds_applied": {
            "high": ">=25 deduped postings and >=30% pay disclosure",
            "medium": "8-24 deduped postings (or >=25 postings with <30% pay disclosure)",
            "low": "<8 deduped postings",
        },
    }


def build_analytics_summary(
    postings: list[dict[str, Any]],
    *,
    target_currency: str = "USD",
    llm_factory: Callable[[], BaseChatModel] | None = None,
) -> dict[str, Any]:
    """Run all deterministic demand, compensation, skill, and confidence computations."""
    demand = compute_demand_metrics(postings)
    compensation = compute_compensation_metrics(postings, target_currency=target_currency)
    skills_result = analyze_skills_with_batching(postings, llm_factory=llm_factory)
    confidence = determine_confidence_profile(
        deduped_count=demand["total_postings"],
        disclosure_rate=compensation["disclosure_rate"],
        disclosed_count=compensation["disclosed_count"],
    )

    return {
        "demand": demand,
        "compensation": compensation,
        "skills": {
            "top_skills": skills_result["top_skills"],
            "unique_skills_detected": skills_result["unique_skills_detected"],
            "was_batched": skills_result["was_batched"],
            "batch_count": skills_result["batch_count"],
        },
        "batch_analyses": skills_result["batch_analyses"],
        "confidence": confidence,
    }
