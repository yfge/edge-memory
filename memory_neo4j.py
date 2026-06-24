from __future__ import annotations

import math
import os
import re
import time
import uuid
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


NEO4J_URI = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.environ.get("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.environ.get("NEO4J_PASSWORD", "memory-password")
CONCEPTS_PATH = Path(os.environ.get("MEMORY_CONCEPTS_PATH", Path(__file__).with_name("concepts.fixed.json")))

TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9_./-]*|\d+")

SCHEMA_CYPHER = [
    "CREATE CONSTRAINT concept_node_id IF NOT EXISTS FOR (n:ConceptNode) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT memory_edge_id IF NOT EXISTS FOR (e:MemoryEdge) REQUIRE e.id IS UNIQUE",
    "CREATE CONSTRAINT mention_index_key IF NOT EXISTS FOR (m:MentionIndex) REQUIRE (m.edge_id, m.normalized, m.mention_type) IS UNIQUE",
    "CREATE INDEX concept_node_name IF NOT EXISTS FOR (n:ConceptNode) ON (n.name)",
    "CREATE INDEX concept_node_parent_id IF NOT EXISTS FOR (n:ConceptNode) ON (n.parent_id)",
    "CREATE INDEX memory_edge_created_at IF NOT EXISTS FOR (e:MemoryEdge) ON (e.created_at)",
    "CREATE INDEX mention_index_normalized IF NOT EXISTS FOR (m:MentionIndex) ON (m.normalized)",
]

def load_concepts(path: Path = CONCEPTS_PATH) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    concepts = data["concepts"] if isinstance(data, dict) else data
    for concept in concepts:
        concept.setdefault("aliases", [])
        concept.setdefault("parent_id", "")
        concept.setdefault("idf_weight", 1.0)
        missing = {"id", "name", "description", "keywords"} - set(concept)
        if missing:
            raise ValueError(f"Concept {concept.get('id', '<unknown>')} missing {sorted(missing)}")
    return concepts


CONCEPTS = load_concepts()
ALL_KEYWORDS = [
    token
    for concept in CONCEPTS
    for token in [concept["name"], *concept.get("aliases", []), *concept["keywords"]]
]
KNOWN_MENTIONS = {
    "Neo4j": "tech",
    "Graphiti": "tech",
    "Python": "tech",
    "ConceptNode": "architecture",
    "MemoryEdge": "architecture",
    "EdgeConceptLink": "architecture",
    "MentionIndex": "architecture",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def split_episodes(text: str) -> list[str]:
    chunks = re.split(r"\n\s*\n|(?<=[。！？!?])\s+", text.strip())
    episodes = [normalize(chunk) for chunk in chunks if normalize(chunk)]
    return episodes or ([normalize(text)] if normalize(text) else [])


def summarize(text: str, limit: int = 110) -> str:
    text = normalize(text)
    return text if len(text) <= limit else text[: limit - 3].rstrip() + "..."


def vectorize(text: str) -> dict[str, float]:
    lower = text.lower()
    counts = Counter(match.group(0).lower() for match in TOKEN_RE.finditer(text))
    for keyword in ALL_KEYWORDS:
        key = keyword.lower()
        if key in lower:
            counts[key] += 3
    return dict(counts)


def cosine(left: dict[str, float], right: dict[str, float]) -> float:
    if not left or not right:
        return 0.0
    dot = sum(value * right.get(key, 0.0) for key, value in left.items())
    left_norm = math.sqrt(sum(value * value for value in left.values()))
    right_norm = math.sqrt(sum(value * value for value in right.values()))
    return dot / (left_norm * right_norm) if left_norm and right_norm else 0.0


def concept_embedding(concept: dict[str, Any]) -> dict[str, float]:
    return vectorize(" ".join([concept["name"], concept["description"], *concept.get("aliases", []), *concept["keywords"]]))


def encode_embedding(value: dict[str, float]) -> str:
    # ponytail: JSON keeps sparse prototype embeddings out of Neo4j vector-index setup.
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def decode_embedding(value: str) -> dict[str, float]:
    return json.loads(value)


def clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def estimate_importance(text: str) -> float:
    lower = text.lower()
    signals = ["must", "bug", "failure", "prod", "regression", "important", "必须", "失败", "线上", "回归", "关键"]
    return clamp(0.35 + min(len(text) / 800, 0.25) + 0.08 * sum(signal in lower for signal in signals))


def extract_mentions(text: str) -> list[dict[str, str]]:
    found: dict[tuple[str, str], str] = {}
    lower = text.lower()
    for mention, mention_type in KNOWN_MENTIONS.items():
        if mention.lower() in lower:
            found[(mention.lower(), mention_type)] = mention
    for match in re.finditer(r"\b[\w./-]+\.(?:py|ts|tsx|js|md|yml|yaml|toml|sql|json|sh)\b", text):
        mention = match.group(0)
        found[(mention.lower(), "file")] = mention
    for match in re.finditer(r"\b[A-Za-z][A-Za-z0-9_-]{2,}\b", text):
        mention = match.group(0)
        if "-" in mention or "_" in mention or any(ch.isupper() for ch in mention[1:]):
            found.setdefault((mention.lower(), "entity"), mention)
    return [
        {"mention": mention, "normalized": normalized, "mention_type": mention_type}
        for (normalized, mention_type), mention in sorted(found.items())
    ]


class Neo4jMemory:
    def __init__(self, uri: str = NEO4J_URI, user: str = NEO4J_USER, password: str = NEO4J_PASSWORD):
        try:
            from neo4j import GraphDatabase
        except ImportError as exc:
            raise RuntimeError("Install dependency first: python -m pip install -r requirements.txt") from exc
        self.driver = GraphDatabase.driver(uri, auth=(user, password))
        with self.driver.session() as session:
            session.run("RETURN 1").consume()
            self.create_schema(session)
            self.seed_concepts(session)

    def close(self) -> None:
        self.driver.close()

    def create_schema(self, session: Any) -> None:
        for statement in SCHEMA_CYPHER:
            session.run(statement).consume()

    def seed_concepts(self, session: Any) -> None:
        concept_ids = [concept["id"] for concept in CONCEPTS]
        session.run(
            "MATCH (c:ConceptNode) WHERE NOT c.id IN $ids DETACH DELETE c",
            {"ids": concept_ids},
        ).consume()
        for concept in CONCEPTS:
            session.run(
                """
                MERGE (c:ConceptNode {id: $id})
                SET c.name = $name,
                    c.description = $description,
                    c.keywords = $keywords,
                    c.aliases = $aliases,
                    c.parent_id = $parent_id,
                    c.idf_weight = $idf_weight,
                    c.embedding = $embedding
                """,
                {
                    **concept,
                    "embedding": encode_embedding(concept_embedding(concept)),
                },
            ).consume()

    def match_concepts(self, text: str, limit: int = 3) -> list[dict[str, Any]]:
        text_vector = vectorize(text)
        lower = text.lower()
        with self.driver.session() as session:
            rows = session.run("MATCH (c:ConceptNode) RETURN c").data()
        matches = []
        for row in rows:
            node = dict(row["c"])
            keywords = [node["name"], *node.get("aliases", []), *node["keywords"]]
            keyword_hits = sum(1 for keyword in keywords if keyword.lower() in lower)
            keyword_score = min(1.0, keyword_hits / 3)
            semantic_score = cosine(text_vector, decode_embedding(node["embedding"]))
            score = clamp((0.65 * semantic_score + 0.35 * keyword_score) * node.get("idf_weight", 1.0))
            if score > 0:
                matches.append({"id": node["id"], "name": node["name"], "score": score})
        return sorted(matches, key=lambda item: item["score"], reverse=True)[:limit]

    def ingest_memory(
        self,
        text: str,
        source: str = "user",
        confidence: float = 0.8,
        importance: float | None = None,
        supersedes_edge_id: str | None = None,
    ) -> list[str]:
        edge_ids = []
        with self.driver.session() as session:
            for episode in split_episodes(text):
                edge_id = str(uuid.uuid4())
                matched_concepts = self.match_concepts(episode, limit=3)
                edge_importance = estimate_importance(episode) if importance is None else clamp(importance)
                session.execute_write(
                    self._create_memory_edge,
                    {
                        "id": edge_id,
                        "raw_text": episode,
                        "summary": summarize(episode),
                        "created_at": utc_now(),
                        "source": source,
                        "confidence": clamp(confidence),
                        "importance": edge_importance,
                        "embedding": encode_embedding(vectorize(episode)),
                        "supersedes_edge_id": supersedes_edge_id or "",
                        "concepts": [
                            {
                                "id": concept["id"],
                                "weight": clamp(concept["score"]),
                                "role": "primary" if index == 0 else "supporting",
                            }
                            for index, concept in enumerate(matched_concepts)
                        ],
                        "mentions": extract_mentions(episode),
                    },
                )
                edge_ids.append(edge_id)
        return edge_ids

    @staticmethod
    def _create_memory_edge(tx: Any, params: dict[str, Any]) -> None:
        tx.run(
            """
            CREATE (e:MemoryEdge {
                id: $id,
                raw_text: $raw_text,
                summary: $summary,
                created_at: $created_at,
                source: $source,
                confidence: $confidence,
                importance: $importance,
                embedding: $embedding,
                supersedes_edge_id: $supersedes_edge_id
            })
            WITH e
            UNWIND $concepts AS concept
            MATCH (c:ConceptNode {id: concept.id})
            CREATE (e)-[:LINKS_TO {weight: concept.weight, role: concept.role}]->(c)
            """,
            params,
        ).consume()
        tx.run(
            """
            MATCH (e:MemoryEdge {id: $id})
            UNWIND $mentions AS mention
            MERGE (m:MentionIndex {
                edge_id: $id,
                normalized: mention.normalized,
                mention_type: mention.mention_type
            })
            SET m.mention = mention.mention
            MERGE (e)-[:MENTIONS]->(m)
            """,
            params,
        ).consume()
        if params["supersedes_edge_id"]:
            tx.run(
                """
                MATCH (newer:MemoryEdge {id: $id}), (older:MemoryEdge {id: $supersedes_edge_id})
                MERGE (newer)-[:SUPERSEDES]->(older)
                """,
                params,
            ).consume()

    def retrieve_memory(self, query: str, limit: int = 5, concept_limit: int = 4) -> list[dict[str, Any]]:
        query_vector = vectorize(query)
        query_concepts = self.match_concepts(query, limit=concept_limit)
        if not query_concepts:
            return []
        concept_score_by_id = {concept["id"]: concept["score"] for concept in query_concepts}
        with self.driver.session() as session:
            rows = session.run(
                """
                MATCH (e:MemoryEdge)-[link:LINKS_TO]->(c:ConceptNode)
                WHERE c.id IN $concept_ids
                WITH e, collect({
                    id: c.id,
                    name: c.name,
                    link_weight: link.weight,
                    role: link.role
                }) AS matched_concepts
                OPTIONAL MATCH (newer:MemoryEdge)
                WHERE newer.supersedes_edge_id = e.id
                WITH e, matched_concepts, count(newer) > 0 AS is_superseded
                RETURN e, matched_concepts, is_superseded
                """,
                {"concept_ids": list(concept_score_by_id)},
            ).data()

        ranked = []
        now = time.time()
        for row in rows:
            edge = dict(row["e"])
            matched_concepts = [
                {**concept, "query_weight": concept_score_by_id[concept["id"]]} for concept in row["matched_concepts"]
            ]
            concept_match = sum(item["link_weight"] * item["query_weight"] for item in matched_concepts)
            hit_count = len(matched_concepts)
            convergence = 1.0 + 0.25 * max(0, hit_count - 1)
            edge_similarity = max(0.0, cosine(query_vector, decode_embedding(edge["embedding"])))
            created_ts = datetime.fromisoformat(edge["created_at"]).timestamp()
            age_days = max(0.0, (now - created_ts) / 86400)
            recency = 1 / (1 + age_days / 30)
            score = 0.45 * concept_match * convergence + 0.25 * edge_similarity + 0.20 * edge["importance"] + 0.10 * recency
            if row["is_superseded"]:
                score *= 0.2
            ranked.append(
                {
                    "id": edge["id"],
                    "score": round(score, 4),
                    "hit_count": hit_count,
                    "edge_similarity": round(edge_similarity, 4),
                    "importance": edge["importance"],
                    "is_superseded": row["is_superseded"],
                    "raw_text": edge["raw_text"],
                    "summary": edge["summary"],
                    "source": edge["source"],
                    "created_at": edge["created_at"],
                    "matched_concepts": matched_concepts,
                }
            )
        return sorted(ranked, key=lambda item: item["score"], reverse=True)[:limit]

    def clear_demo(self) -> None:
        with self.driver.session() as session:
            session.run(
                """
                MATCH (e:MemoryEdge)
                WHERE e.source STARTS WITH 'demo-'
                DETACH DELETE e
                """
            ).consume()
            session.run(
                """
                MATCH (m:MentionIndex)
                WHERE NOT (m)<-[:MENTIONS]-(:MemoryEdge)
                DELETE m
                """
            ).consume()


def ingest_memory(text: str) -> list[str]:
    db = Neo4jMemory()
    try:
        return db.ingest_memory(text)
    finally:
        db.close()


def retrieve_memory(query: str) -> list[dict[str, Any]]:
    db = Neo4jMemory()
    try:
        return db.retrieve_memory(query)
    finally:
        db.close()


def demo() -> None:
    db = Neo4jMemory()
    try:
        db.clear_demo()
        samples = [
            "Agent 长期记忆原型采用固定 ConceptNode 作为语义坐标，MemoryEdge 作为动态记忆超边，不让会话无限增加知识节点。",
            "一条 MemoryEdge 可以连接多个 ConceptNode，边上保存 raw_text、summary、created_at、source、confidence、importance 和 supersedes_edge_id。",
            "EdgeConceptLink 保存 edge_id、concept_id、weight 和 role，用来表达记忆边与多个概念节点之间的加权连接。",
            "MentionIndex 保存边里出现的人名、项目名、文件名、技术名等实体提及，避免实体成为无限增长的固定节点。",
            "检索时 query embedding 先映射到 top-k ConceptNode，再从这些概念节点反查相关 MemoryEdge。",
            "如果多个概念节点命中同一条 MemoryEdge，就视为多节点汇合，并提高该记忆边的得分。",
            "scoring 包含概念匹配权重、命中节点数量、edge embedding 相似度、importance、recency 和 superseded penalty。",
            "图扩散要限制深度，一跳 query nodes 到 memory edges 通常足够，二跳可用于联想，三跳以上容易跑偏。",
            "高频泛化 ConceptNode 需要 IDF 降权，稀有且区分度高的节点在检索中应该贡献更大。",
            "Neo4j property graph 不原生支持超边，所以工程上用 MemoryEdge 节点加 LINKS_TO 关系模拟记忆超边。",
        ]
        for index, text in enumerate(samples, start=1):
            db.ingest_memory(text, source=f"demo-{index}")

        query = "query embedding 如何通过固定 ConceptNode 找到多节点汇合的 MemoryEdge"
        results = db.retrieve_memory(query, limit=4)
        assert results, "demo should return memories"
        assert results[0]["hit_count"] >= 2, "top result should show multi-concept convergence"

        print("DATABASE SCHEMA")
        for statement in SCHEMA_CYPHER:
            print(statement + ";")
        print("\nGRAPH MODEL")
        print("(:MemoryEdge)-[:LINKS_TO {weight, role}]->(:ConceptNode)")
        print("(:MemoryEdge)-[:MENTIONS]->(:MentionIndex)")
        print("(:MemoryEdge)-[:SUPERSEDES]->(:MemoryEdge)")
        print("\nQUERY:", query)
        print("TOP RESULTS")
        for rank, item in enumerate(results, start=1):
            concepts = ", ".join(f"{c['name']}({c['link_weight']:.2f})" for c in item["matched_concepts"])
            print(f"\n#{rank} score={item['score']} hit_count={item['hit_count']} source={item['source']}")
            print(f"matched_concepts: {concepts}")
            print(f"summary: {item['summary']}")
            print(f"raw_text: {item['raw_text']}")
    finally:
        db.close()


if __name__ == "__main__":
    demo()
