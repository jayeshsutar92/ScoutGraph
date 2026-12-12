import re
import time
from typing import Any
from urllib.parse import urlsplit

import httpx
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from app.core.config import get_settings

_COUNTRY_LOCATION_HINTS: tuple[tuple[tuple[str, ...], str, str], ...] = (
    (
        (
            "india",
            "bangalore",
            "bengaluru",
            "mumbai",
            "delhi",
            "ncr",
            "gurgaon",
            "gurugram",
            "noida",
            "hyderabad",
            "pune",
            "chennai",
            "kolkata",
        ),
        "in",
        "INR",
    ),
    (
        (
            "usa",
            "united states",
            "u.s.",
            "texas",
            "austin",
            "dallas",
            "houston",
            "san antonio",
            "california",
            "san francisco",
            "los angeles",
            "new york",
            "nyc",
            "seattle",
            "boston",
            "chicago",
            "atlanta",
            "denver",
            "remote us",
        ),
        "us",
        "USD",
    ),
    (
        (
            "uk",
            "united kingdom",
            "england",
            "scotland",
            "london",
            "manchester",
            "birmingham",
            "edinburgh",
            "bristol",
        ),
        "gb",
        "GBP",
    ),
    (
        ("canada", "toronto", "vancouver", "montreal", "ottawa", "calgary"),
        "ca",
        "CAD",
    ),
    (
        ("australia", "sydney", "melbourne", "brisbane", "perth"),
        "au",
        "AUD",
    ),
    (
        ("germany", "berlin", "munich", "frankfurt", "hamburg"),
        "de",
        "EUR",
    ),
    (
        ("singapore",),
        "sg",
        "SGD",
    ),
)

_LEGAL_SUFFIXES = re.compile(
    r"\b(inc|incorporated|llc|ltd|limited|pvt|private|corp|corporation|gmbh|plc|co|llp)\b\.?",
    re.IGNORECASE,
)
_PAREN_TAGS = re.compile(r"[\(\[\{].*?[\)\]\}]")
_TRAILING_LOCATION_SEP = re.compile(r"\s[-–|@]\s.*$")
_NON_ALNUM = re.compile(r"[^a-z0-9\s]+")
_MULTI_SPACE = re.compile(r"\s+")


def resolve_country_and_currency(location: str | None) -> tuple[str, str]:
    """Map a user location string to an Adzuna country code and default currency."""
    if not location:
        return "us", "USD"

    lowered = location.strip().lower()
    for hints, country_code, currency in _COUNTRY_LOCATION_HINTS:
        if any(hint in lowered for hint in hints):
            return country_code, currency
    return "us", "USD"


class AdzunaSearchInput(BaseModel):
    """Arguments schema for the Adzuna jobs search tool."""

    role: str = Field(..., min_length=1, description="Target job title or keywords.")
    location: str = Field(default="", description="City, state, or region filter.")
    country: str = Field(default="us", min_length=2, max_length=2, description="Two-letter Adzuna country code.")
    page: int = Field(default=1, ge=1, le=20, description="1-based pagination page index.")
    results_per_page: int = Field(default=25, ge=1, le=50, description="Number of results per page (max 50).")
    max_days_old: int | None = Field(default=30, ge=1, le=180, description="Maximum posting age in days.")
    sort_by: str = Field(default="relevance", description="Adzuna sort mode: relevance, date, or salary.")


def _normalize_adzuna_item(item: dict[str, Any], country: str, currency: str) -> dict[str, Any]:
    """Extract a uniform posting dictionary from an Adzuna API result item."""
    company_obj = item.get("company")
    company_name = (
        company_obj.get("display_name", "")
        if isinstance(company_obj, dict)
        else str(company_obj or "")
    )

    location_obj = item.get("location")
    location_name = (
        location_obj.get("display_name", "")
        if isinstance(location_obj, dict)
        else str(location_obj or "")
    )

    category_obj = item.get("category")
    category_label = (
        category_obj.get("label", "")
        if isinstance(category_obj, dict)
        else str(category_obj or "")
    )

    return {
        "id": str(item.get("id") or ""),
        "title": str(item.get("title") or "").strip(),
        "company": company_name.strip(),
        "location": location_name.strip(),
        "description": str(item.get("description") or "").strip(),
        "salary_min": item.get("salary_min"),
        "salary_max": item.get("salary_max"),
        "salary_is_predicted": str(item.get("salary_is_predicted") or "0"),
        "contract_type": item.get("contract_type"),
        "contract_time": item.get("contract_time"),
        "created": item.get("created"),
        "redirect_url": str(item.get("redirect_url") or "").strip(),
        "category": category_label.strip(),
        "country": country,
        "currency": currency,
    }


def _currency_for_country(country: str) -> str:
    """Return the standard currency for an Adzuna country code."""
    mapping = {
        "in": "INR",
        "us": "USD",
        "gb": "GBP",
        "ca": "CAD",
        "au": "AUD",
        "de": "EUR",
        "sg": "SGD",
    }
    return mapping.get(country.lower(), "USD")


def _execute_adzuna_request(
    *,
    role: str,
    location: str,
    country: str,
    page: int,
    results_per_page: int,
    max_days_old: int | None,
    sort_by: str,
    max_transport_attempts: int = 3,
    backoff_base_seconds: float = 0.6,
) -> dict[str, Any]:
    """Execute a resilient HTTP GET against the Adzuna Jobs API."""
    settings = get_settings()
    if not settings.adzuna_app_id or not settings.adzuna_app_key:
        return {
            "ok": False,
            "status_code": None,
            "count": 0,
            "results": [],
            "error": "Adzuna credentials (ADZUNA_APP_ID / ADZUNA_APP_KEY) are not configured.",
            "country": country,
            "page": page,
        }

    normalized_country = country.strip().lower() or "us"
    currency = _currency_for_country(normalized_country)
    endpoint = f"{settings.adzuna_base_url.rstrip('/')}/{normalized_country}/search/{page}"

    params: dict[str, str | int] = {
        "app_id": settings.adzuna_app_id,
        "app_key": settings.adzuna_app_key,
        "what": role.strip(),
        "results_per_page": max(1, min(results_per_page, 50)),
        "sort_by": sort_by if sort_by in {"relevance", "date", "salary"} else "relevance",
    }
    if location.strip():
        params["where"] = location.strip()
    if max_days_old is not None:
        params["max_days_old"] = max_days_old

    last_error = "Unknown Adzuna request failure."
    last_status: int | None = None

    with httpx.Client(timeout=settings.http_timeout_seconds) as client:
        for attempt in range(max_transport_attempts):
            try:
                response = client.get(endpoint, params=params)
                last_status = response.status_code

                if response.status_code == 200:
                    payload = response.json()
                    raw_results = payload.get("results") or []
                    normalized = [
                        _normalize_adzuna_item(item, normalized_country, currency)
                        for item in raw_results
                        if isinstance(item, dict)
                    ]
                    return {
                        "ok": True,
                        "status_code": 200,
                        "count": int(payload.get("count") or len(normalized)),
                        "results": normalized,
                        "error": None,
                        "country": normalized_country,
                        "page": page,
                    }

                if response.status_code == 429 or response.status_code >= 500:
                    retry_after_raw = response.headers.get("Retry-After")
                    wait_seconds = (
                        min(float(retry_after_raw), 3.0)
                        if retry_after_raw and retry_after_raw.replace(".", "", 1).isdigit()
                        else backoff_base_seconds * (2**attempt)
                    )
                    last_error = f"Adzuna API returned HTTP {response.status_code}."
                    if attempt < max_transport_attempts - 1:
                        time.sleep(wait_seconds)
                        continue
                    break

                last_error = f"Adzuna API returned HTTP {response.status_code}."
                break

            except httpx.TimeoutException:
                last_error = f"Adzuna API request timed out after {settings.http_timeout_seconds}s."
                if attempt < max_transport_attempts - 1:
                    time.sleep(backoff_base_seconds * (2**attempt))
                    continue
                break
            except httpx.HTTPError as exc:
                last_error = f"Adzuna HTTP client error: {exc.__class__.__name__}."
                if attempt < max_transport_attempts - 1:
                    time.sleep(backoff_base_seconds * (2**attempt))
                    continue
                break
            except ValueError:
                last_error = "Adzuna API returned invalid JSON."
                break

    return {
        "ok": False,
        "status_code": last_status,
        "count": 0,
        "results": [],
        "error": last_error,
        "country": normalized_country,
        "page": page,
    }


@tool("search_adzuna_jobs", args_schema=AdzunaSearchInput)
def search_adzuna_jobs(
    role: str,
    location: str = "",
    country: str = "us",
    page: int = 1,
    results_per_page: int = 25,
    max_days_old: int | None = 30,
    sort_by: str = "relevance",
) -> dict[str, Any]:
    """Search live job postings from the official Adzuna Jobs API."""
    return _execute_adzuna_request(
        role=role,
        location=location,
        country=country,
        page=page,
        results_per_page=results_per_page,
        max_days_old=max_days_old,
        sort_by=sort_by,
    )


def normalize_title(title: str) -> str:
    """Normalize a job title for deterministic cross-variant deduplication."""
    cleaned = _PAREN_TAGS.sub(" ", title)
    cleaned = _TRAILING_LOCATION_SEP.sub("", cleaned)
    cleaned = _NON_ALNUM.sub(" ", cleaned.lower())
    return _MULTI_SPACE.sub(" ", cleaned).strip()


def normalize_company(company: str) -> str:
    """Normalize a company name by stripping legal suffixes and punctuation."""
    cleaned = _LEGAL_SUFFIXES.sub(" ", company.lower())
    cleaned = _NON_ALNUM.sub(" ", cleaned)
    return _MULTI_SPACE.sub(" ", cleaned).strip()


def normalize_location(location: str) -> str:
    """Normalize location text to its primary locality token."""
    primary = location.split(",")[0].strip().lower()
    cleaned = _NON_ALNUM.sub(" ", primary)
    return _MULTI_SPACE.sub(" ", cleaned).strip()


def canonicalize_url(url: str) -> str:
    """Strip tracking query parameters and fragments from a redirect URL."""
    if not url:
        return ""
    parts = urlsplit(url.strip())
    if not parts.netloc:
        return url.strip().lower()
    return f"{parts.scheme.lower()}://{parts.netloc.lower()}{parts.path.rstrip('/')}"


def _richness_score(posting: dict[str, Any]) -> tuple[int, int, int]:
    """Score a posting so deduplication retains the most informative record."""
    has_salary = int(posting.get("salary_min") is not None or posting.get("salary_max") is not None)
    both_bounds = int(posting.get("salary_min") is not None and posting.get("salary_max") is not None)
    desc_len = len(str(posting.get("description") or ""))
    return (has_salary, both_bounds, desc_len)


def deduplicate_postings(postings: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Deduplicate postings across IDs, canonical URLs, and normalized title/company keys."""
    deduped: list[dict[str, Any]] = []
    index_by_id: dict[str, int] = {}
    index_by_url: dict[str, int] = {}
    index_by_signature: dict[tuple[str, str, str], int] = {}
    removed = 0

    for posting in postings:
        ext_id = str(posting.get("id") or "").strip()
        canon_url = canonicalize_url(str(posting.get("redirect_url") or ""))
        norm_company = normalize_company(str(posting.get("company") or ""))
        norm_title = normalize_title(str(posting.get("title") or ""))
        norm_loc = normalize_location(str(posting.get("location") or ""))

        matched_idx: int | None = None
        if ext_id and ext_id in index_by_id:
            matched_idx = index_by_id[ext_id]
        elif canon_url and canon_url in index_by_url:
            matched_idx = index_by_url[canon_url]
        elif norm_company and norm_title:
            sig = (norm_company, norm_title, norm_loc)
            if sig in index_by_signature:
                matched_idx = index_by_signature[sig]

        if matched_idx is not None:
            removed += 1
            if _richness_score(posting) > _richness_score(deduped[matched_idx]):
                deduped[matched_idx] = posting
            continue

        new_idx = len(deduped)
        deduped.append(posting)
        if ext_id:
            index_by_id[ext_id] = new_idx
        if canon_url:
            index_by_url[canon_url] = new_idx
        if norm_company and norm_title:
            index_by_signature[(norm_company, norm_title, norm_loc)] = new_idx

    return deduped, removed
