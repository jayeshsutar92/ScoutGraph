import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.agent.analytics import (
    analyze_skills_with_batching,
    build_analytics_summary,
    chunk_postings,
    compute_compensation_metrics,
    compute_demand_metrics,
    determine_confidence_profile,
)
from app.agent.nodes import make_analyze_market_node, make_write_brief_node
from app.agent.state import build_initial_state
from app.schemas.brief import MarketBrief, render_brief_markdown


class _BatchFakeStructured:
    def __init__(self, handler: Any) -> None:
        self._handler = handler

    def invoke(self, messages: list[Any]) -> Any:
        return self._handler(messages)


class _BatchFakeLLM:
    def __init__(self, handler: Any) -> None:
        self._handler = handler

    def with_structured_output(self, schema: type[Any]) -> _BatchFakeStructured:
        return _BatchFakeStructured(lambda msgs: self._handler(schema, msgs))


class AnalyticsAndBriefTests(unittest.TestCase):
    def test_compensation_normalization_hourly_annual_q1_median_q3(self) -> None:
        postings = [
            # Hourly rate: $50/hr -> $50 * 2080 = $104,000
            {
                "id": "1",
                "title": "Data Analyst ($50/hr)",
                "description": "Contract role paid hourly.",
                "salary_min": 50,
                "salary_max": 50,
                "currency": "USD",
            },
            # Annual range: midpoint = $120,000
            {
                "id": "2",
                "title": "Data Analyst",
                "description": "Full-time annual role.",
                "salary_min": 110000,
                "salary_max": 130000,
                "currency": "USD",
            },
            # Annual single bound: $140,000
            {
                "id": "3",
                "title": "Senior Data Analyst",
                "description": "Annual salary per annum.",
                "salary_min": 140000,
                "salary_max": None,
                "currency": "USD",
            },
            # Annual range: midpoint = $160,000
            {
                "id": "4",
                "title": "Lead Data Analyst",
                "description": "Annual base pay.",
                "salary_min": 150000,
                "salary_max": 170000,
                "currency": "USD",
            },
            # Undisclosed
            {
                "id": "5",
                "title": "Data Analyst",
                "description": "Competitive salary.",
                "salary_min": None,
                "salary_max": None,
                "currency": "USD",
            },
        ]

        comp = compute_compensation_metrics(postings, target_currency="USD")
        self.assertEqual(comp["disclosed_count"], 4)
        self.assertEqual(comp["undisclosed_count"], 1)
        self.assertEqual(comp["disclosure_pct"], 80.0)
        # Sorted annual values: [104000, 120000, 140000, 160000]
        # Q1 (pos=0.75) = 104000 + 0.75*(120000-104000) = 116000
        # Median (pos=1.5) = 130000
        # Q3 (pos=2.25) = 140000 + 0.25*(160000-140000) = 145000
        self.assertEqual(comp["q1"], 116000.0)
        self.assertEqual(comp["median"], 130000.0)
        self.assertEqual(comp["q3"], 145000.0)
        self.assertIn("116,000", comp["salary_band_text"])
        self.assertIn("130,000", comp["salary_band_text"])

    def test_zero_salary_edge_case(self) -> None:
        postings = [
            {"id": "1", "title": "Analyst", "description": "No pay listed", "salary_min": None, "salary_max": None},
            {"id": "2", "title": "Analyst", "description": "Zero pay", "salary_min": 0, "salary_max": -10},
        ]
        comp = compute_compensation_metrics(postings, target_currency="INR")
        self.assertEqual(comp["disclosed_count"], 0)
        self.assertIsNone(comp["median"])
        self.assertIsNone(comp["q1"])
        self.assertIsNone(comp["q3"])
        self.assertEqual(comp["salary_band_text"], "Insufficient disclosed salary data")

    def test_skill_alias_merging_and_once_per_posting_deduplication(self) -> None:
        postings = [
            {
                "id": "1",
                "title": "Backend Engineer (Postgres / JS)",
                "description": (
                    "Must know PostgreSQL, postgres, psql, JavaScript, js, React.js, react, "
                    "Amazon Web Services, AWS, K8s, and Kubernetes."
                ),
            },
            {
                "id": "2",
                "title": "Data Engineer",
                "description": "Strong Postgres and Python skills required.",
            },
        ]
        skills_res = analyze_skills_with_batching(postings)
        counts = {item["skill"]: item["posting_count"] for item in skills_res["top_skills"]}

        # Posting 1 mentions Postgres 3 times -> counted ONCE; Posting 2 mentions it -> total 2.
        self.assertEqual(counts["PostgreSQL"], 2)
        # JS/JavaScript, React.js/React, AWS/Amazon Web Services, K8s/Kubernetes each appear only in posting 1 -> 1.
        self.assertEqual(counts["JavaScript"], 1)
        self.assertEqual(counts["React"], 1)
        self.assertEqual(counts["AWS"], 1)
        self.assertEqual(counts["Kubernetes"], 1)
        self.assertEqual(counts["Python"], 1)

    def test_large_dataset_over_200_postings_splits_and_merges_batches(self) -> None:
        postings = [
            {
                "id": f"p-{i}",
                "title": "Data Analyst",
                "company": f"Employer {i % 10}",
                "description": "Needs SQL, Python, and PowerBI." if i % 2 == 0 else "Needs SQL and Tableau.",
                "salary_min": 1000000,
                "salary_max": 1400000,
                "currency": "INR",
                "created": datetime.now(timezone.utc).isoformat(),
            }
            for i in range(215)
        ]

        chunks = chunk_postings(postings, batch_size=45)
        self.assertEqual(len(chunks), 5)  # 45*4 + 35 = 215
        self.assertTrue(all(len(c) <= 45 for c in chunks))

        def batch_handler(schema: type[Any], messages: list[Any]) -> Any:
            return {
                "items": [
                    {"posting_index": 0, "skills": ["dbt", "Postgres"]},
                ]
            }

        summary = build_analytics_summary(
            postings,
            target_currency="INR",
            llm_factory=lambda: _BatchFakeLLM(batch_handler),
        )
        self.assertTrue(summary["skills"]["was_batched"])
        self.assertEqual(summary["skills"]["batch_count"], 5)
        self.assertEqual(len(summary["batch_analyses"]), 5)

        skill_map = {s["skill"]: s["posting_count"] for s in summary["skills"]["top_skills"]}
        self.assertEqual(skill_map["SQL"], 215)
        self.assertEqual(skill_map["Python"], 108)
        self.assertEqual(skill_map["Power BI"], 108)
        self.assertEqual(skill_map["Tableau"], 107)

    def test_demand_recency_and_confidence_thresholds(self) -> None:
        now = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
        postings = [
            {"company": "Alpha", "created": (now - timedelta(hours=5)).isoformat()},
            {"company": "Alpha", "created": (now - timedelta(days=3)).isoformat()},
            {"company": "Beta", "created": (now - timedelta(days=15)).isoformat()},
            {"company": "Gamma", "created": (now - timedelta(days=45)).isoformat()},
        ]
        demand = compute_demand_metrics(postings, reference_now=now)
        self.assertEqual(demand["total_postings"], 4)
        self.assertEqual(demand["recency"]["last_24h"], 1)
        self.assertEqual(demand["recency"]["last_7d"], 2)
        self.assertEqual(demand["recency"]["last_30d"], 3)
        self.assertEqual(demand["recency"]["older_than_30d"], 1)
        self.assertEqual(demand["top_employers"][0], {"company": "Alpha", "count": 2})

        self.assertEqual(determine_confidence_profile(25, 0.30, 10)["overall"], "High")
        self.assertEqual(determine_confidence_profile(25, 0.20, 5)["overall"], "Medium")
        self.assertEqual(determine_confidence_profile(10, 0.50, 5)["overall"], "Medium")
        self.assertEqual(determine_confidence_profile(7, 0.80, 6)["overall"], "Low")

    def test_write_brief_node_zero_postings_and_markdown_rendering(self) -> None:
        state = build_initial_state("Rare Role, Nowhere")
        state["role"] = "Rare Role"
        state["location"] = "Nowhere"
        state["currency"] = "USD"
        state["deduped_postings"] = []

        analyze_node = make_analyze_market_node(llm_factory=lambda: _BatchFakeLLM(lambda s, m: {}))
        state.update(analyze_node(state))

        write_node = make_write_brief_node(llm_factory=lambda: _BatchFakeLLM(lambda s, m: {}))
        brief_update = write_node(state)

        brief = MarketBrief.model_validate(brief_update["market_brief"])
        self.assertEqual(brief.insights[0].confidence, "Low")
        self.assertEqual(brief.insights[0].posting_count, 0)
        self.assertEqual(brief.recommendations.salary_band, "Insufficient disclosed salary data")
        self.assertEqual(brief.hiring_outlook.status, "Hard to fill")

        md = render_brief_markdown(brief)
        self.assertIn("# Talent Market Scout Brief", md)
        self.assertIn("[Low Confidence | 0 postings]", md)
        self.assertIn("Insufficient disclosed salary data", md)
        self.assertEqual(md, brief_update["market_brief_markdown"])


if __name__ == "__main__":
    unittest.main()
