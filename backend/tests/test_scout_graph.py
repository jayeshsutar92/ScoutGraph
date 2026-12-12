import sys
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.agent.graph import build_scout_graph
from app.agent.nodes import ClarificationResolution, IntakeExtraction
from app.agent.state import build_initial_state
from app.agent.tools import (
    _execute_adzuna_request,
    deduplicate_postings,
    resolve_country_and_currency,
)
from app.main import app
from app.schemas.brief import (
    BriefInsight,
    BriefRecommendations,
    HiringOutlook,
    MarketBrief,
)


class _FakeStructuredRunnable:
    def __init__(self, handler: Any) -> None:
        self._handler = handler

    def invoke(self, messages: list[Any]) -> Any:
        return self._handler(messages)


class _FakeBoundToolLLM:
    def __init__(self, tool_calls: list[dict[str, Any]]) -> None:
        self._tool_calls = tool_calls

    def invoke(self, messages: list[Any]) -> AIMessage:
        return AIMessage(content="", tool_calls=self._tool_calls)


class _FakeLLM:
    def __init__(self, *, structured_handler: Any, tool_calls: list[dict[str, Any]] | None = None) -> None:
        self._structured_handler = structured_handler
        self._tool_calls = tool_calls or []

    def with_structured_output(self, schema: type[Any]) -> _FakeStructuredRunnable:
        return _FakeStructuredRunnable(lambda msgs: self._structured_handler(schema, msgs))

    def bind_tools(self, tools: list[Any]) -> _FakeBoundToolLLM:
        return _FakeBoundToolLLM(self._tool_calls)


def _sample_postings(count: int, *, prefix: str = "Data Analyst") -> list[dict[str, Any]]:
    return [
        {
            "id": f"job-{i}",
            "title": f"{prefix} {i}",
            "company": f"Company {i}",
            "location": "Bangalore",
            "description": f"Role description {i}",
            "salary_min": 1000000 + i * 10000,
            "salary_max": 1500000 + i * 10000,
            "salary_is_predicted": "0",
            "redirect_url": f"https://example.com/jobs/{i}",
            "country": "in",
            "currency": "INR",
        }
        for i in range(count)
    ]


class ScoutGraphTests(unittest.TestCase):
    def test_ambiguous_request_pauses_and_resumes_with_command(self) -> None:
        def structured_handler(schema: type[Any], messages: list[Any]) -> Any:
            if schema is IntakeExtraction:
                return IntakeExtraction(
                    role="Engineer",
                    location="Texas",
                    seniority=None,
                    work_mode=None,
                    currency="USD",
                    is_clear=False,
                    clarifying_questions=[
                        "Which engineering discipline are you targeting?",
                        "What seniority level do you prefer?",
                    ],
                    note="Role 'Engineer' is too broad.",
                )
            if schema is ClarificationResolution:
                return ClarificationResolution(
                    role="Backend Software Engineer",
                    location="Austin, Texas",
                    seniority="senior",
                    work_mode="hybrid",
                    currency="USD",
                    note="Clarified to Senior Backend Software Engineer in Austin, Texas.",
                )
            if schema is MarketBrief:
                return MarketBrief(
                    summary="Analyzed 12 Backend Software Engineer postings in Austin, Texas.",
                    insights=[
                        BriefInsight(
                            finding="12 deduplicated postings retrieved for Backend Software Engineer.",
                            confidence="Medium",
                            posting_count=12,
                        )
                    ],
                    recommendations=BriefRecommendations(
                        suggested_title="Senior Backend Software Engineer",
                        salary_band="USD 1,027,500 – 1,082,500 (median: USD 1,055,000)",
                        top_skills=["Python", "PostgreSQL"],
                    ),
                    hiring_outlook=HiringOutlook(
                        status="Competitive",
                        reason="Moderate active supply with 12 matching postings.",
                    ),
                    run_notes=[],
                )
            raise AssertionError(f"Unexpected schema: {schema}")

        fake_llm = _FakeLLM(
            structured_handler=structured_handler,
            tool_calls=[
                {
                    "name": "search_adzuna_jobs",
                    "args": {
                        "role": "senior Backend Software Engineer",
                        "location": "Austin, Texas",
                        "country": "us",
                        "page": 1,
                        "results_per_page": 25,
                    },
                    "id": "call-1",
                }
            ],
        )
        graph = build_scout_graph(checkpointer=MemorySaver(), llm_factory=lambda: fake_llm)
        config = {"configurable": {"thread_id": "thread-ambiguous-1"}}

        with patch(
            "app.agent.tools._execute_adzuna_request",
            return_value={
                "ok": True,
                "status_code": 200,
                "count": 12,
                "results": _sample_postings(12, prefix="Senior Backend Engineer"),
                "error": None,
                "country": "us",
                "page": 1,
            },
        ):
            paused_result = graph.invoke(build_initial_state("Engineer, Texas"), config=config)
            self.assertIn("__interrupt__", paused_result)
            interrupt_payload = paused_result["__interrupt__"][0].value
            self.assertEqual(len(interrupt_payload["questions"]), 2)

            resumed_result = graph.invoke(
                Command(resume="Senior Backend Software Engineer, Austin, hybrid"),
                config=config,
            )

        self.assertNotIn("__interrupt__", resumed_result)
        self.assertEqual(resumed_result["role"], "Backend Software Engineer")
        self.assertEqual(resumed_result["location"], "Austin, Texas")
        self.assertEqual(len(resumed_result["deduped_postings"]), 12)
        self.assertEqual(resumed_result["retry_count"], 0)

    def test_clear_request_skips_clarify_node(self) -> None:
        def structured_handler(schema: type[Any], messages: list[Any]) -> Any:
            if schema is IntakeExtraction:
                return IntakeExtraction(
                    role="Data Analyst",
                    location="Bangalore",
                    seniority=None,
                    work_mode=None,
                    currency="INR",
                    is_clear=True,
                    clarifying_questions=[],
                    note="Clear role and location.",
                )
            if schema is MarketBrief:
                return MarketBrief(
                    summary="Analyzed 15 Data Analyst postings in Bangalore.",
                    insights=[
                        BriefInsight(
                            finding="15 deduplicated postings observed in Bangalore.",
                            confidence="Medium",
                            posting_count=15,
                        )
                    ],
                    recommendations=BriefRecommendations(
                        suggested_title="Data Analyst",
                        salary_band="INR 1,285,000 – 1,355,000 (median: INR 1,320,000)",
                        top_skills=["SQL", "Python"],
                    ),
                    hiring_outlook=HiringOutlook(
                        status="Competitive",
                        reason="Moderate demand across 15 Bangalore postings.",
                    ),
                    run_notes=[],
                )
            raise AssertionError(f"Unexpected schema: {schema}")

        fake_llm = _FakeLLM(
            structured_handler=structured_handler,
            tool_calls=[
                {
                    "name": "search_adzuna_jobs",
                    "args": {"role": "Data Analyst", "location": "Bangalore", "country": "in", "page": 1},
                    "id": "call-clear-1",
                }
            ],
        )
        graph = build_scout_graph(checkpointer=MemorySaver(), llm_factory=lambda: fake_llm)
        config = {"configurable": {"thread_id": "thread-clear-1"}}

        with patch(
            "app.agent.tools._execute_adzuna_request",
            return_value={
                "ok": True,
                "status_code": 200,
                "count": 15,
                "results": _sample_postings(15),
                "error": None,
                "country": "in",
                "page": 1,
            },
        ):
            result = graph.invoke(build_initial_state("Data Analyst, Bangalore"), config=config)

        self.assertNotIn("__interrupt__", result)
        self.assertEqual(result["role"], "Data Analyst")
        self.assertEqual(result["location"], "Bangalore")
        self.assertEqual(result["currency"], "INR")
        self.assertEqual(len(result["deduped_postings"]), 15)
        self.assertEqual(result["retry_count"], 0)

    def test_broaden_search_stops_at_retry_count_two(self) -> None:
        def structured_handler(schema: type[Any], messages: list[Any]) -> Any:
            if schema is IntakeExtraction:
                return IntakeExtraction(
                    role="Staff Quantum Compiler Engineer",
                    location="Austin, Texas",
                    seniority="staff",
                    work_mode=None,
                    currency="USD",
                    is_clear=True,
                    clarifying_questions=[],
                    note="Clear.",
                )
            if schema is MarketBrief:
                return MarketBrief(
                    summary="Limited market activity for Staff Quantum Compiler Engineer in Austin, Texas.",
                    insights=[
                        BriefInsight(
                            finding="Only 2 postings retrieved after broadening.",
                            confidence="Low",
                            posting_count=2,
                        )
                    ],
                    recommendations=BriefRecommendations(
                        suggested_title="Staff Quantum Compiler Engineer",
                        salary_band="USD 1,252,500 – 1,257,500 (median: USD 1,255,000)",
                        top_skills=[],
                    ),
                    hiring_outlook=HiringOutlook(
                        status="Hard to fill",
                        reason="Very narrow posting volume after broadening retries.",
                    ),
                    run_notes=[],
                )
            raise AssertionError(f"Unexpected schema: {schema}")

        fake_llm = _FakeLLM(structured_handler=structured_handler, tool_calls=[])
        graph = build_scout_graph(checkpointer=MemorySaver(), llm_factory=lambda: fake_llm)
        config = {"configurable": {"thread_id": "thread-retry-cap"}}

        with patch(
            "app.agent.tools._execute_adzuna_request",
            return_value={
                "ok": True,
                "status_code": 200,
                "count": 2,
                "results": _sample_postings(2, prefix="Compiler Engineer"),
                "error": None,
                "country": "us",
                "page": 1,
            },
        ) as mock_fetch:
            result = graph.invoke(
                build_initial_state("Staff Quantum Compiler Engineer, Austin, Texas"),
                config=config,
            )

        self.assertEqual(result["retry_count"], 2)
        self.assertGreaterEqual(mock_fetch.call_count, 3)

    def test_deduplicate_postings_merges_title_variants_and_keeps_richer(self) -> None:
        postings = [
            {
                "id": "1",
                "title": "Data Analyst (Remote) - Bangalore",
                "company": "Acme Pvt. Ltd.",
                "location": "Bangalore, Karnataka",
                "description": "Short desc",
                "salary_min": None,
                "salary_max": None,
                "redirect_url": "https://jobs.example.com/1?utm_source=a",
            },
            {
                "id": "2",
                "title": "Data Analyst",
                "company": "Acme",
                "location": "Bangalore",
                "description": "Longer detailed job description with SQL and Python",
                "salary_min": 1200000,
                "salary_max": 1600000,
                "redirect_url": "https://jobs.example.com/2?utm_source=b",
            },
            {
                "id": "3",
                "title": "Senior Data Analyst",
                "company": "Beta Corp",
                "location": "Bangalore",
                "description": "Distinct role",
                "salary_min": None,
                "salary_max": None,
                "redirect_url": "https://jobs.example.com/3",
            },
        ]
        deduped, removed = deduplicate_postings(postings)
        self.assertEqual(removed, 1)
        self.assertEqual(len(deduped), 2)
        self.assertEqual(deduped[0]["id"], "2")

    def test_adzuna_429_and_timeout_degrade_gracefully(self) -> None:
        rate_limited = httpx.Response(429, headers={"Retry-After": "0"})
        with (
            patch("app.agent.tools.get_settings") as mock_settings,
            patch("httpx.Client.get", return_value=rate_limited),
        ):
            mock_settings.return_value.adzuna_app_id = "id"
            mock_settings.return_value.adzuna_app_key = "key"
            mock_settings.return_value.adzuna_base_url = "https://api.adzuna.com/v1/api/jobs"
            mock_settings.return_value.http_timeout_seconds = 5.0

            res = _execute_adzuna_request(
                role="Data Analyst",
                location="Bangalore",
                country="in",
                page=1,
                results_per_page=10,
                max_days_old=30,
                sort_by="relevance",
                max_transport_attempts=2,
                backoff_base_seconds=0.0,
            )

        self.assertFalse(res["ok"])
        self.assertEqual(res["status_code"], 429)
        self.assertEqual(res["results"], [])

        with (
            patch("app.agent.tools.get_settings") as mock_settings,
            patch("httpx.Client.get", side_effect=httpx.ReadTimeout("timed out")),
        ):
            mock_settings.return_value.adzuna_app_id = "id"
            mock_settings.return_value.adzuna_app_key = "key"
            mock_settings.return_value.adzuna_base_url = "https://api.adzuna.com/v1/api/jobs"
            mock_settings.return_value.http_timeout_seconds = 5.0

            timeout_res = _execute_adzuna_request(
                role="Data Analyst",
                location="Bangalore",
                country="in",
                page=1,
                results_per_page=10,
                max_days_old=30,
                sort_by="relevance",
                max_transport_attempts=1,
                backoff_base_seconds=0.0,
            )

        self.assertFalse(timeout_res["ok"])
        self.assertIn("timed out", timeout_res["error"])

    def test_country_currency_resolution(self) -> None:
        self.assertEqual(resolve_country_and_currency("Bangalore, India"), ("in", "INR"))
        self.assertEqual(resolve_country_and_currency("Austin, Texas"), ("us", "USD"))
        self.assertEqual(resolve_country_and_currency("London"), ("gb", "GBP"))

    def test_fastapi_health_and_hitl_routes(self) -> None:
        client = TestClient(app)
        health = client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json(), {"status": "ok"})

        missing_resume = client.post("/api/scout/resume", json={"thread_id": "nonexistent", "answers": "Backend"})
        self.assertEqual(missing_resume.status_code, 404)

        def structured_handler(schema: type[Any], messages: list[Any]) -> Any:
            if schema is IntakeExtraction:
                return IntakeExtraction(
                    role="Engineer",
                    location="Texas",
                    seniority=None,
                    work_mode=None,
                    currency="USD",
                    is_clear=False,
                    clarifying_questions=["Which engineering specialty?"],
                    note="Ambiguous.",
                )
            if schema is ClarificationResolution:
                return ClarificationResolution(
                    role="Data Engineer",
                    location="Texas",
                    seniority="mid",
                    work_mode="remote",
                    currency="USD",
                    note="Resolved.",
                )
            return MarketBrief(
                summary="Analyzed 10 Data Engineer postings in Texas.",
                insights=[
                    BriefInsight(
                        finding="10 deduplicated postings matched in Texas.",
                        confidence="Medium",
                        posting_count=10,
                    )
                ],
                recommendations=BriefRecommendations(
                    suggested_title="Data Engineer",
                    salary_band="USD 1,272,500 – 1,317,500 (median: USD 1,295,000)",
                    top_skills=["SQL", "Python"],
                ),
                hiring_outlook=HiringOutlook(
                    status="Hard to fill",
                    reason="Moderate sample size in a specialized engineering market.",
                ),
                run_notes=[],
            )

        fake_llm = _FakeLLM(structured_handler=structured_handler, tool_calls=[])
        test_graph = build_scout_graph(checkpointer=MemorySaver(), llm_factory=lambda: fake_llm)

        with (
            patch("app.api.routes.scout_graph", test_graph),
            patch(
                "app.agent.tools._execute_adzuna_request",
                return_value={
                    "ok": True,
                    "status_code": 200,
                    "count": 10,
                    "results": _sample_postings(10, prefix="Data Engineer"),
                    "error": None,
                    "country": "us",
                    "page": 1,
                },
            ),
        ):
            start_res = client.post(
                "/api/scout/start",
                json={"raw_request": "Engineer, Texas", "thread_id": "api-hitl-1"},
            )
            self.assertEqual(start_res.status_code, 200)
            start_body = start_res.json()
            self.assertEqual(start_body["status"], "paused")
            self.assertEqual(start_body["questions"], ["Which engineering specialty?"])

            resume_res = client.post(
                "/api/scout/resume",
                json={"thread_id": "api-hitl-1", "answers": "Mid-level Data Engineer, remote"},
            )
            self.assertEqual(resume_res.status_code, 200)
            resume_body = resume_res.json()
            self.assertEqual(resume_body["status"], "completed")
            self.assertEqual(resume_body["role"], "Data Engineer")
            self.assertEqual(resume_body["deduped_postings_count"], 10)
            self.assertIsNotNone(resume_body["market_brief"])
            self.assertIn("# Talent Market Scout Brief", resume_body["market_brief_markdown"])


if __name__ == "__main__":
    unittest.main()
