from __future__ import annotations

import unittest

from scripts.evaluate_memory import build_research_context


class ResearchContextTests(unittest.TestCase):
    def test_research_context_states_benchmark_comparability_and_claim_limits(self) -> None:
        steps = [
            {
                "step": "fixed_catalog",
                "verified": True,
                "details": {
                    "concept_count": 2380,
                    "layer_counts": {
                        "layer0": 80,
                        "layer1": 2300,
                    },
                },
            },
            {
                "step": "concept_matching",
                "verified": True,
                "details": {
                    "metrics": {
                        "case_count": 720,
                        "recall_at_5": 1.0,
                        "mrr": 0.9938,
                    }
                },
            },
            {
                "step": "dynamic_edge_boundary",
                "verified": True,
                "details": {
                    "concept_count_before": 2380,
                    "concept_count_after": 2380,
                    "edge_count_before": 0,
                    "edge_count_after": 12,
                },
            },
            {
                "step": "neo4j_convergence_retrieval",
                "verified": True,
                "details": {
                    "metrics": {
                        "case_count": 60,
                        "top1_accuracy": 1.0,
                        "convergence_rate": 1.0,
                    }
                },
            },
        ]

        context = build_research_context(steps, suite="paper")
        benchmark_names = {item["benchmark"] for item in context["public_benchmark_comparison"]}

        self.assertIn("LongMemEval", benchmark_names)
        self.assertIn("LoCoMo", benchmark_names)
        self.assertIn("RULER", benchmark_names)
        self.assertFalse(
            next(item for item in context["public_benchmark_comparison"] if item["benchmark"] == "LongMemEval")[
                "directly_comparable"
            ]
        )
        self.assertIn("random_fixed_concept", context["internal_baselines"])
        self.assertLess(context["internal_baselines"]["random_fixed_concept"]["recall_at_5"], 0.01)
        self.assertTrue(context["claims"]["better_than"])
        self.assertTrue(context["claims"]["worse_than"])
        self.assertTrue(context["claims"]["not_claimed"])


if __name__ == "__main__":
    unittest.main()
