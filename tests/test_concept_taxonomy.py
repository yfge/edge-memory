from __future__ import annotations

import json
from pathlib import Path
import unittest

from memory_neo4j import CONCEPTS_PATH, load_concepts


class ConceptTaxonomyTests(unittest.TestCase):
    def test_fixed_concepts_are_sourced_thinking_primitives_not_generated_matrix(self) -> None:
        payload = json.loads(Path(CONCEPTS_PATH).read_text(encoding="utf-8"))

        self.assertNotIn("generation", payload)
        self.assertIn("sources", payload)
        self.assertIn("seed_primitives", payload)
        self.assertIn("derivation", payload)
        self.assertIn("operational_anchors", payload["derivation"])
        self.assertIn("profiles", payload["derivation"])

        seeds = payload["seed_primitives"]
        self.assertGreaterEqual(len(seeds), 80)
        self.assertLessEqual(len(seeds), 200)

        seed_ids = {seed["id"] for seed in seeds}
        traditions = {seed["tradition"] for seed in seeds}
        required_traditions = {
            "aristotle_categories",
            "kant_categories",
            "peirce_categories",
            "ranganathan_pmest",
            "bloom_anderson_krathwohl",
            "toulmin_argument",
            "wordnet_schema",
            "scientific_reasoning",
            "cognitive_memory",
        }
        self.assertTrue(required_traditions <= traditions)

        concepts = load_concepts()
        self.assertGreaterEqual(len(concepts), 2000)
        self.assertLessEqual(len(concepts), 5000)

        layer_counts = {
            layer: sum(1 for concept in concepts if concept["layer"] == layer)
            for layer in {concept["layer"] for concept in concepts}
        }
        self.assertGreaterEqual(layer_counts.get("layer0", 0), 80)
        self.assertGreaterEqual(layer_counts.get("layer1", 0), 800)
        self.assertLessEqual(layer_counts.get("layer1", 0), 3000)

        cognitive_roles = {concept["cognitive_role"] for concept in concepts}
        self.assertGreaterEqual(len(cognitive_roles), 10)

        for concept in concepts:
            self.assertIn(concept["source_ref"], payload["sources"])
            self.assertTrue(concept["source_refs"])
            self.assertTrue(set(concept["source_refs"]) <= set(payload["sources"]))
            self.assertTrue(concept["seed_ids"])
            self.assertTrue(set(concept["seed_ids"]) <= seed_ids)
            self.assertTrue(concept["derivation_rule"])
            self.assertTrue(concept["include_when"])
            self.assertTrue(concept["exclude_when"])
            self.assertTrue(concept["negative_examples"])
            self.assertTrue(concept["cognitive_role"])
            self.assertTrue(concept["abstraction_level"])
            self.assertNotIn("domain_id", concept)
            self.assertNotIn("facet_id", concept)
            self.assertNotIn("scope_id", concept)


if __name__ == "__main__":
    unittest.main()
