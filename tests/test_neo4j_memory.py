from __future__ import annotations

import time
import unittest

from memory_neo4j import CONCEPTS, Neo4jMemory


class Neo4jMemoryIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        deadline = time.time() + 60
        last_error: Exception | None = None
        while time.time() < deadline:
            try:
                cls.db = Neo4jMemory()
                return
            except Exception as exc:
                last_error = exc
                time.sleep(1)
        raise RuntimeError("Neo4j did not become ready within 60 seconds") from last_error

    @classmethod
    def tearDownClass(cls) -> None:
        cls.db.clear_source_prefix("test-")
        cls.db.clear_source_prefix("llm-regression")
        cls.db.clear_source_prefix("demo-")
        cls.db.close()

    def setUp(self) -> None:
        self.db.clear_source_prefix("test-")
        self.db.clear_source_prefix("llm-regression")
        self.db.clear_source_prefix("demo-")

    def test_seeded_concepts_are_sourced_thinking_primitives(self) -> None:
        with self.db.driver.session() as session:
            rows = session.run(
                """
                MATCH (c:ConceptNode)
                RETURN c.id AS id,
                       c.name AS name,
                       c.tradition AS tradition,
                       c.source_ref AS source_ref,
                       c.source_refs AS source_refs,
                       c.cognitive_role AS cognitive_role,
                       c.derivation_rule AS derivation_rule
                ORDER BY c.id
                """
            ).data()
        concept_ids = {row["id"] for row in rows}
        traditions = {row["tradition"] for row in rows}

        self.assertEqual(concept_ids, {concept["id"] for concept in CONCEPTS})
        self.assertGreaterEqual(len(concept_ids), 2000)
        self.assertLessEqual(len(concept_ids), 5000)
        self.assertIn("aristotle_categories", traditions)
        self.assertIn("toulmin_argument", traditions)
        self.assertIn("cognitive_memory", traditions)
        self.assertNotIn("concept_anchored_memory", concept_ids)
        self.assertNotIn("edge_concept_incidence", concept_ids)
        self.assertNotIn("neo4j_hyperedge_modeling", concept_ids)
        self.assertNotIn("family_support", concept_ids)
        self.assertTrue(all(row["source_ref"] for row in rows))
        self.assertTrue(all(row["source_refs"] for row in rows))
        self.assertTrue(all(row["cognitive_role"] for row in rows))
        self.assertTrue(all(row["derivation_rule"] for row in rows))

    def test_ingest_creates_edge_links_and_mentions_in_neo4j(self) -> None:
        edge_ids = self.db.ingest_memory(
            "用户要求在 edege-memory 项目里用 Neo4j 实现 Agent 长期记忆原型，"
            "硬性约束是固定概念节点有限，具体实体进入 MentionIndex，参考 docs/schema.md。",
            source="test-ingest",
        )
        self.assertEqual(len(edge_ids), 1)

        with self.db.driver.session() as session:
            row = session.run(
                """
                MATCH (e:MemoryEdge {id: $edge_id})
                OPTIONAL MATCH (e)-[link:LINKS_TO]->(c:ConceptNode)
                OPTIONAL MATCH (e)-[:MENTIONS]->(m:MentionIndex)
                RETURN e.source AS source,
                       count(DISTINCT c) AS linked_concepts,
                       collect(DISTINCT m.normalized) AS mentions
                """,
                {"edge_id": edge_ids[0]},
            ).single()

        self.assertIsNotNone(row)
        self.assertEqual(row["source"], "test-ingest")
        self.assertGreaterEqual(row["linked_concepts"], 2)
        self.assertIn("neo4j", row["mentions"])
        self.assertIn("docs/schema.md", row["mentions"])

    def test_ingest_adds_edges_without_growing_fixed_concepts(self) -> None:
        with self.db.driver.session() as session:
            before_count = session.run("MATCH (c:ConceptNode) RETURN count(c) AS count").single()["count"]

        self.db.ingest_memory(
            "新会话提到 Alice、ProjectPhoenix、Graphiti 和 billing_flow.py，"
            "这些实体必须进入 MentionIndex，不能变成新的 ConceptNode。",
            source="test-fixed-node-boundary",
        )

        with self.db.driver.session() as session:
            after_count = session.run("MATCH (c:ConceptNode) RETURN count(c) AS count").single()["count"]
            edge_count = session.run(
                "MATCH (e:MemoryEdge {source: 'test-fixed-node-boundary'}) RETURN count(e) AS count"
            ).single()["count"]

        self.assertEqual(after_count, before_count)
        self.assertEqual(edge_count, 1)

    def test_retrieve_returns_multi_concept_convergence_from_neo4j(self) -> None:
        self.db.ingest_memory(
            "用户决定在 edege-memory 项目中使用 Neo4j 做 Agent 长期记忆原型，"
            "目标是验证动态 MemoryEdge，约束是固定有限概念节点并把实体放到 MentionIndex。",
            source="test-retrieve-primary",
            importance=0.9,
        )
        self.db.ingest_memory(
            "用户偏好 README 默认英文，同时提供中文 README，并希望回归测试跑真实 Neo4j。",
            source="test-retrieve-mentions",
        )
        self.db.ingest_memory(
            "CI 工作流需要安装 requirements，启动 docker compose，再执行 harness 和 unittest。",
            source="test-retrieve-neo4j",
        )

        results = self.db.retrieve_memory("项目目标 Neo4j Agent 长期记忆 固定有限节点 实体不要膨胀", limit=3)

        self.assertTrue(results)
        self.assertEqual(results[0]["source"], "test-retrieve-primary")
        self.assertGreaterEqual(results[0]["hit_count"], 2)
        matched_ids = {concept["id"] for concept in results[0]["matched_concepts"]}
        self.assertGreaterEqual(len(matched_ids), 2)

    def test_retrieve_handles_llm_style_architecture_summary_scope_shift(self) -> None:
        self.db.ingest_memory(
            "Agent 图记忆架构通过固定的 ConceptNode 作为语义坐标，动态增长 MemoryEdge，"
            "并将实体名称存入 MentionIndex，实现多个概念节点在检索时汇合到同一条边。",
            source="test-llm-style-summary",
            importance=0.9,
        )

        results = self.db.retrieve_memory(
            "固定泛化概念节点 动态记忆边 实体索引 多节点汇合检索",
            limit=3,
        )

        self.assertTrue(results)
        self.assertEqual(results[0]["source"], "test-llm-style-summary")
        self.assertGreaterEqual(results[0]["hit_count"], 2)


if __name__ == "__main__":
    unittest.main()
