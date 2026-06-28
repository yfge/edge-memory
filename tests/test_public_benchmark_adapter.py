from __future__ import annotations

from pathlib import Path
import unittest

from scripts.evaluate_memory import generate_paper_retrieval_cases
from scripts.public_benchmark_adapter import (
    evaluate_public_cases,
    has_synthetic_anchor_tokens,
    load_locomo_cases,
    load_longmemeval_v2_cases,
    load_qmsum_cases,
)


FIXTURES = Path(__file__).with_name("fixtures")


class PublicBenchmarkAdapterTests(unittest.TestCase):
    def test_locomo_fixture_normalizes_public_schema_to_natural_language_cases(self) -> None:
        cases = load_locomo_cases(FIXTURES / "locomo_public_mini.json")

        self.assertEqual(len(cases), 2)
        first = cases[0]
        self.assertEqual(first["benchmark"], "locomo")
        self.assertEqual(first["case_id"], "locomo-mini-1::q1")
        self.assertEqual(first["query"], "What did Alice decide before she updated the deployment plan?")
        self.assertFalse(has_synthetic_anchor_tokens(first["query"]))
        self.assertEqual(first["expected_answer"], "Alice decided to keep the rollback script ready.")
        self.assertEqual(first["ability"], "temporal_reasoning")
        self.assertEqual(first["evidence_sources"], ["locomo:locomo-mini-1:d1", "locomo:locomo-mini-1:d3"])
        self.assertGreaterEqual(len(first["episodes"]), 3)
        self.assertIn("Alice decided to keep rollback.sh ready", first["episodes"][0]["text"])

    def test_longmemeval_v2_fixture_normalizes_haystack_trajectories(self) -> None:
        cases = load_longmemeval_v2_cases(FIXTURES / "lme_v2_public_mini", tier="small")

        self.assertEqual(len(cases), 2)
        first = cases[0]
        self.assertEqual(first["benchmark"], "longmemeval-v2")
        self.assertEqual(first["case_id"], "lmev2-mini-q1")
        self.assertEqual(first["query"], "Which workflow gotcha should the agent remember before running AP validation?")
        self.assertFalse(has_synthetic_anchor_tokens(first["query"]))
        self.assertEqual(first["ability"], "gotcha")
        self.assertEqual(first["evidence_sources"], ["longmemeval-v2:lmev2-mini-q1:traj-ap:turn-2"])
        self.assertEqual(len(first["episodes"]), 2)

    def test_qmsum_fixture_normalizes_meeting_queries_and_spans(self) -> None:
        cases = load_qmsum_cases(FIXTURES / "qmsum_public_mini.json")

        self.assertEqual(len(cases), 2)
        general, specific = cases
        self.assertEqual(general["benchmark"], "qmsum")
        self.assertEqual(general["case_id"], "qmsum-mini-1::general_query-1")
        self.assertEqual(general["query"], "Summarize the whole meeting.")
        self.assertEqual(general["evidence_sources"], [])
        self.assertEqual(specific["case_id"], "qmsum-mini-1::specific_query-1")
        self.assertEqual(specific["ability"], "specific_query")
        self.assertEqual(specific["evidence_sources"], ["qmsum:qmsum-mini-1:turn-1"])
        self.assertIn("rollback script must stay ready", specific["episodes"][1]["text"])

    def test_public_metrics_report_evidence_recall_mrr_and_failures(self) -> None:
        cases = load_locomo_cases(FIXTURES / "locomo_public_mini.json")

        def ranker(case: dict[str, object]) -> list[dict[str, object]]:
            if case["case_id"].endswith("q1"):
                return [
                    {"source": "locomo:locomo-mini-1:d3", "score": 0.98, "matched_concepts": ["time", "procedure"]},
                    {"source": "locomo:locomo-mini-1:d1", "score": 0.83, "matched_concepts": ["evidence"]},
                ]
            return [
                {"source": "locomo:locomo-mini-1:d1", "score": 0.55, "matched_concepts": ["irrelevant"]},
            ]

        def reader(case: dict[str, object], results: list[dict[str, object]]) -> dict[str, object]:
            if case["case_id"].endswith("q1"):
                return {
                    "answer": "Alice decided to keep the rollback script ready.",
                    "is_correct": True,
                    "judge_reason": "semantic match",
                    "cited_sources": [item["source"] for item in results],
                }
            return {
                "answer": "UNKNOWN",
                "is_correct": False,
                "judge_reason": "missing evidence",
                "cited_sources": [],
            }

        result = evaluate_public_cases(cases, ranker=ranker, top_k=5, reader=reader)

        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["benchmark"], "locomo")
        self.assertEqual(result["case_count"], 2)
        self.assertEqual(result["metrics"]["evidence_recall_at_1"], 0.5)
        self.assertEqual(result["metrics"]["evidence_recall_at_5"], 0.5)
        self.assertEqual(result["metrics"]["hit_rate_at_5"], 0.5)
        self.assertEqual(result["metrics"]["mrr"], 0.5)
        self.assertEqual(result["metrics"]["reader_answer_accuracy"], 0.5)
        self.assertEqual(result["metrics"]["reader_exact_or_contained"], 0.5)
        self.assertEqual(result["ability_breakdown"]["temporal_reasoning"]["case_count"], 1)
        self.assertEqual(len(result["failed_cases"]), 1)
        self.assertEqual(result["failed_cases"][0]["case_id"], "locomo-mini-1::q2")
        self.assertEqual(len(result["reader_failed_cases"]), 1)
        self.assertEqual(result["reader_failed_cases"][0]["case_id"], "locomo-mini-1::q2")

    def test_paper_retrieval_queries_are_natural_language_not_anchor_id_prompts(self) -> None:
        cases = generate_paper_retrieval_cases(25)

        self.assertTrue(cases)
        for case in cases:
            self.assertFalse(has_synthetic_anchor_tokens(case["query"]), case["query"])
            self.assertNotIn("qxzv", case["query"])
            self.assertNotIn("no-semantic-anchor", case["query"])
            self.assertNotIn("目标记忆", case["query"])
            self.assertTrue(case["query"].endswith("?") or case["query"].endswith("？"), case["query"])


if __name__ == "__main__":
    unittest.main()
