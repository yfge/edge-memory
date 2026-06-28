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
    "CREATE INDEX concept_node_tradition IF NOT EXISTS FOR (n:ConceptNode) ON (n.tradition)",
    "CREATE INDEX concept_node_cognitive_role IF NOT EXISTS FOR (n:ConceptNode) ON (n.cognitive_role)",
    "CREATE INDEX memory_edge_created_at IF NOT EXISTS FOR (e:MemoryEdge) ON (e.created_at)",
    "CREATE INDEX mention_index_normalized IF NOT EXISTS FOR (m:MentionIndex) ON (m.normalized)",
]


def dedupe_strings(values: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for value in values:
        normalized = re.sub(r"\s+", " ", str(value)).strip()
        if normalized and normalized not in seen:
            seen.add(normalized)
            output.append(normalized)
    return output


def normalize_concept(concept: dict[str, Any], sources: dict[str, Any], *, layer: str, derivation_rule: str) -> dict[str, Any]:
    normalized = dict(concept)
    normalized.setdefault("aliases", [])
    normalized.setdefault("parent_id", "")
    normalized.setdefault("idf_weight", 1.0)
    normalized.setdefault("source_refs", [normalized.get("source_ref", "")])
    normalized.setdefault("seed_ids", [normalized["id"]])
    normalized.setdefault("derivation_rule", derivation_rule)
    normalized.setdefault("layer", layer)
    normalized.setdefault(
        "include_when",
        f"Use when the memory/query is about {normalized.get('name', normalized['id'])} as a reusable semantic coordinate.",
    )
    normalized.setdefault(
        "exclude_when",
        "Do not use for concrete people, projects, files, vendors, or one-off entities that should remain mentions.",
    )
    normalized.setdefault("negative_examples", ["A concrete entity mention without reusable semantic role."])
    missing = {
        "id",
        "name",
        "description",
        "keywords",
        "tradition",
        "source_ref",
        "source_refs",
        "cognitive_role",
        "abstraction_level",
        "include_when",
        "exclude_when",
        "negative_examples",
        "seed_ids",
        "derivation_rule",
        "layer",
    } - set(normalized)
    if missing:
        raise ValueError(f"Concept {normalized.get('id', '<unknown>')} missing {sorted(missing)}")
    if normalized["source_ref"] not in sources:
        raise ValueError(f"Concept {normalized['id']} references unknown source_ref {normalized['source_ref']}")
    undeclared = set(normalized["source_refs"]) - set(sources)
    if undeclared:
        raise ValueError(f"Concept {normalized['id']} references unknown source_refs {sorted(undeclared)}")
    old_axis_fields = {"domain_id", "facet_id", "scope_id"} & set(normalized)
    if old_axis_fields:
        raise ValueError(f"Concept {normalized['id']} contains obsolete fields {sorted(old_axis_fields)}")
    normalized["aliases"] = dedupe_strings(list(normalized.get("aliases", [])))
    normalized["keywords"] = dedupe_strings(list(normalized["keywords"]))
    normalized["source_refs"] = dedupe_strings(list(normalized["source_refs"]))
    normalized["seed_ids"] = dedupe_strings(list(normalized["seed_ids"]))
    normalized["negative_examples"] = dedupe_strings(list(normalized["negative_examples"]))
    return normalized


def derived_operational_concept(
    anchor: dict[str, Any],
    lens: dict[str, Any],
    seed_ids: set[str],
    sources: dict[str, Any],
) -> dict[str, Any]:
    anchor_id = anchor["id"]
    lens_id = lens["id"]
    source_refs = dedupe_strings([*anchor["source_refs"], *lens["source_refs"]])
    lens_seed_id = lens.get("seed_id", lens_id)
    if lens_seed_id not in seed_ids:
        raise ValueError(f"Lens {lens_id} references unknown seed_id {lens_seed_id}")
    concept = {
        "id": f"op_{anchor_id}__{lens_id}",
        "name": f"{anchor['name']} / {lens['name']}",
        "description": (
            f"{anchor['description']} Interpret this operational anchor through the cognitive lens "
            f"'{lens['name']}': {lens['description']}"
        ),
        "tradition": anchor.get("tradition", "operational_anchor"),
        "source_ref": source_refs[0],
        "source_refs": source_refs,
        "cognitive_role": f"{anchor['cognitive_role']}__{lens['cognitive_role']}",
        "abstraction_level": "operational",
        "parent_id": anchor_id,
        "idf_weight": round(float(anchor.get("idf_weight", 1.0)) * float(lens.get("idf_weight", 1.0)), 4),
        "aliases": dedupe_strings([
            anchor["name"],
            lens["name"],
            *anchor.get("aliases", []),
            *lens.get("aliases", []),
        ]),
        "keywords": dedupe_strings([
            anchor["id"],
            lens_id,
            anchor["name"],
            lens["name"],
            anchor["cognitive_role"],
            lens["cognitive_role"],
            *anchor.get("keywords", []),
            *lens.get("keywords", []),
        ]),
        "seed_ids": dedupe_strings([*anchor.get("seed_ids", []), lens_seed_id]),
        "derivation_rule": "layer1_profile_lens",
        "layer": "layer1",
        "operational_anchor_id": anchor_id,
        "lens_id": lens_id,
        "include_when": f"{anchor['include_when']} Use this variant when the relevant cognitive lens is {lens['name']}.",
        "exclude_when": f"{anchor['exclude_when']} Also exclude when {lens['name']} is only a literal word and not the reasoning role.",
        "negative_examples": dedupe_strings([*anchor.get("negative_examples", []), *lens.get("negative_examples", [])]),
    }
    return normalize_concept(concept, sources, layer="layer1", derivation_rule="layer1_profile_lens")


def derive_layered_concepts(payload: dict[str, Any], sources: dict[str, Any]) -> list[dict[str, Any]]:
    seeds_raw = payload.get("seed_primitives")
    derivation = payload.get("derivation")
    if not isinstance(seeds_raw, list) or not seeds_raw:
        raise ValueError("concepts.fixed.json must contain non-empty seed_primitives")
    if not isinstance(derivation, dict):
        raise ValueError("concepts.fixed.json must contain derivation metadata")

    seeds = [normalize_concept(seed, sources, layer="layer0", derivation_rule="seed_primitive") for seed in seeds_raw]
    seed_ids = {seed["id"] for seed in seeds}
    seed_by_id = {seed["id"]: seed for seed in seeds}

    profiles = derivation.get("profiles", {})
    anchors_raw = derivation.get("operational_anchors", [])
    if not isinstance(profiles, dict) or not profiles:
        raise ValueError("derivation.profiles must be a non-empty object")
    if not isinstance(anchors_raw, list) or not anchors_raw:
        raise ValueError("derivation.operational_anchors must be a non-empty list")

    lens_by_id: dict[str, dict[str, Any]] = {}
    for profile_name, lens_ids in profiles.items():
        if not isinstance(lens_ids, list) or not lens_ids:
            raise ValueError(f"Profile {profile_name} must contain lens ids")
        for lens_id in lens_ids:
            seed = seed_by_id.get(lens_id)
            if seed is None:
                raise ValueError(f"Profile {profile_name} references unknown lens seed {lens_id}")
            lens_by_id[lens_id] = {
                "id": lens_id,
                "name": seed["name"],
                "description": seed["description"],
                "source_refs": seed["source_refs"],
                "seed_id": seed["id"],
                "cognitive_role": seed["cognitive_role"],
                "abstraction_level": seed["abstraction_level"],
                "idf_weight": seed["idf_weight"],
                "aliases": seed.get("aliases", []),
                "keywords": seed.get("keywords", []),
                "negative_examples": seed.get("negative_examples", []),
            }

    operational_anchors = [
        normalize_concept(
            {**anchor, "seed_ids": [lens_id for lens_id in profiles[anchor["profile"]][:1]]},
            sources,
            layer="layer1",
            derivation_rule="operational_anchor",
        )
        for anchor in anchors_raw
    ]
    concepts = [*seeds, *operational_anchors]
    for anchor in operational_anchors:
        for lens_id in profiles[anchor["profile"]]:
            concepts.append(derived_operational_concept(anchor, lens_by_id[lens_id], seed_ids, sources))

    expected_count = derivation.get("expected_concept_count")
    if expected_count is not None and int(expected_count) != len(concepts):
        raise ValueError(f"Derived concept count mismatch: expected {expected_count}, got {len(concepts)}")
    if not 2000 <= len(concepts) <= 5000:
        raise ValueError(f"Derived fixed concept catalog must contain 2000-5000 concepts, got {len(concepts)}")
    return concepts


def load_concepts(path: Path = CONCEPTS_PATH) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("concepts.fixed.json must be an object with sources and concepts")
    if "generation" in data:
        raise ValueError("concepts.fixed.json must use sourced explicit concepts, not generated axes")
    sources = data.get("sources", {})
    if not isinstance(sources, dict) or not sources:
        raise ValueError("concepts.fixed.json must define non-empty sources")
    if "seed_primitives" in data:
        return derive_layered_concepts(data, sources)
    concepts = data.get("concepts")
    if not isinstance(concepts, list) or not concepts:
        raise ValueError("concepts.fixed.json must contain seed_primitives or a non-empty concepts list")
    return [normalize_concept(concept, sources, layer=concept.get("layer", "layer0"), derivation_rule=concept.get("derivation_rule", "explicit")) for concept in concepts]


CONCEPTS = load_concepts()
ALL_KEYWORDS = sorted({
    token
    for concept in CONCEPTS
    for token in [
        concept["id"],
        concept["name"],
        concept["description"],
        concept["include_when"],
        *concept.get("aliases", []),
        *concept["keywords"],
    ]
})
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
    return vectorize(
        " ".join(
            [
                concept["id"],
                concept["name"],
                concept["description"],
                concept["include_when"],
                concept["exclude_when"],
                concept["cognitive_role"],
                concept["abstraction_level"],
                concept["layer"],
                *concept.get("aliases", []),
                *concept["keywords"],
            ]
        )
    )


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


def score_memory_candidate(
    query_vector: dict[str, float],
    edge_embedding: dict[str, float],
    matched_concepts: list[dict[str, float]],
    mention_match: float,
    importance: float,
    created_at: str,
    is_superseded: bool,
    now: float | None = None,
) -> dict[str, float | int]:
    concept_match = sum(item["link_weight"] * item["query_weight"] for item in matched_concepts)
    hit_count = len(matched_concepts)
    convergence = 1.0 + 0.25 * max(0, hit_count - 1)
    edge_similarity = max(0.0, cosine(query_vector, edge_embedding))
    created_ts = datetime.fromisoformat(created_at).timestamp()
    age_days = max(0.0, ((now or time.time()) - created_ts) / 86400)
    recency = 1 / (1 + age_days / 30)
    score = (
        0.40 * concept_match * convergence
        + 0.20 * edge_similarity
        + 0.15 * mention_match
        + 0.15 * importance
        + 0.10 * recency
    )
    if is_superseded:
        score *= 0.2
    return {
        "score": round(score, 4),
        "hit_count": hit_count,
        "edge_similarity": round(edge_similarity, 4),
        "mention_match": round(mention_match, 4),
    }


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
        self._concept_nodes = [
            {
                **concept,
                "embedding_vector": concept_embedding(concept),
            }
            for concept in CONCEPTS
        ]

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
        rows = [
            {
                **concept,
                "embedding": encode_embedding(concept_embedding(concept)),
            }
            for concept in CONCEPTS
        ]
        session.run(
            """
            UNWIND $rows AS row
            MERGE (c:ConceptNode {id: row.id})
            SET c.name = row.name,
                c.description = row.description,
                c.keywords = row.keywords,
                c.aliases = row.aliases,
                c.parent_id = row.parent_id,
                c.idf_weight = row.idf_weight,
                c.tradition = row.tradition,
                c.source_ref = row.source_ref,
                c.source_refs = row.source_refs,
                c.cognitive_role = row.cognitive_role,
                c.abstraction_level = row.abstraction_level,
                c.include_when = row.include_when,
                c.exclude_when = row.exclude_when,
                c.negative_examples = row.negative_examples,
                c.seed_ids = row.seed_ids,
                c.derivation_rule = row.derivation_rule,
                c.layer = row.layer,
                c.operational_anchor_id = row.operational_anchor_id,
                c.lens_id = row.lens_id,
                c.embedding = row.embedding
            REMOVE c.domain_id, c.facet_id, c.scope_id
            """,
            {"rows": rows},
        ).consume()

    def match_concepts(self, text: str, limit: int = 3) -> list[dict[str, Any]]:
        text_vector = vectorize(text)
        lower = text.lower()
        text_tokens = {match.group(0).lower() for match in TOKEN_RE.finditer(text)}
        matches = []
        for node in self._concept_nodes:
            keywords = [node["id"], node["name"], *node.get("aliases", []), *node["keywords"]]
            keyword_hits = sum(1 for keyword in keywords if keyword.lower() in lower)
            keyword_score = min(1.0, keyword_hits / 3)
            semantic_score = cosine(text_vector, node["embedding_vector"])
            score = clamp((0.65 * semantic_score + 0.35 * keyword_score) * node.get("idf_weight", 1.0))
            if node["id"].lower() in text_tokens:
                score = max(score, 3.0 if node["id"].startswith("op_") else 2.0)
            if score > 0:
                matches.append(
                    {
                        "id": node["id"],
                        "name": node["name"],
                        "score": score,
                        "tradition": node.get("tradition", ""),
                        "source_ref": node.get("source_ref", ""),
                        "source_refs": node.get("source_refs", []),
                        "seed_ids": node.get("seed_ids", []),
                        "cognitive_role": node.get("cognitive_role", ""),
                        "abstraction_level": node.get("abstraction_level", ""),
                        "layer": node.get("layer", ""),
                        "derivation_rule": node.get("derivation_rule", ""),
                    }
                )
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
                matched_concepts = self.match_concepts(episode, limit=12)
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

    def retrieve_memory(
        self,
        query: str,
        limit: int = 5,
        concept_limit: int = 12,
        allowed_sources: set[str] | list[str] | None = None,
        source_prefix: str | None = None,
    ) -> list[dict[str, Any]]:
        query_vector = vectorize(query)
        query_concepts = self.match_concepts(query, limit=concept_limit)
        if not query_concepts:
            return []
        concept_score_by_id = {concept["id"]: concept["score"] for concept in query_concepts}
        query_mentions = {mention["normalized"] for mention in extract_mentions(query)}
        with self.driver.session() as session:
            rows = session.run(
                """
                MATCH (e:MemoryEdge)-[link:LINKS_TO]->(c:ConceptNode)
                WHERE c.id IN $concept_ids
                  AND ($allowed_sources IS NULL OR e.source IN $allowed_sources)
                  AND ($source_prefix IS NULL OR e.source STARTS WITH $source_prefix)
                WITH e, collect({
                    id: c.id,
                    name: c.name,
                    tradition: c.tradition,
                    source_ref: c.source_ref,
                    source_refs: c.source_refs,
                    seed_ids: c.seed_ids,
                    cognitive_role: c.cognitive_role,
                    abstraction_level: c.abstraction_level,
                    layer: c.layer,
                    derivation_rule: c.derivation_rule,
                    link_weight: link.weight,
                    role: link.role
                }) AS matched_concepts
                OPTIONAL MATCH (e)-[:MENTIONS]->(m:MentionIndex)
                WITH e, matched_concepts, collect(DISTINCT m.normalized) AS mentions
                OPTIONAL MATCH (newer:MemoryEdge)
                WHERE newer.supersedes_edge_id = e.id
                WITH e, matched_concepts, mentions, count(newer) > 0 AS is_superseded
                RETURN e, matched_concepts, mentions, is_superseded
                """,
                {
                    "concept_ids": list(concept_score_by_id),
                    "allowed_sources": sorted(allowed_sources) if allowed_sources is not None else None,
                    "source_prefix": source_prefix,
                },
            ).data()

        ranked = []
        now = time.time()
        for row in rows:
            edge = dict(row["e"])
            matched_concepts = [
                {**concept, "query_weight": concept_score_by_id[concept["id"]]} for concept in row["matched_concepts"]
            ]
            edge_mentions = set(row.get("mentions", []))
            mention_match = len(query_mentions & edge_mentions) / max(1, len(query_mentions)) if query_mentions else 0.0
            score_parts = score_memory_candidate(
                query_vector=query_vector,
                edge_embedding=decode_embedding(edge["embedding"]),
                matched_concepts=matched_concepts,
                mention_match=mention_match,
                importance=edge["importance"],
                created_at=edge["created_at"],
                is_superseded=row["is_superseded"],
                now=now,
            )
            ranked.append(
                {
                    "id": edge["id"],
                    "score": score_parts["score"],
                    "hit_count": score_parts["hit_count"],
                    "edge_similarity": score_parts["edge_similarity"],
                    "mention_match": score_parts["mention_match"],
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
        self.clear_source_prefix("demo-")

    def clear_source_prefix(self, source_prefix: str) -> None:
        with self.driver.session() as session:
            session.run(
                """
                MATCH (e:MemoryEdge)
                WHERE e.source STARTS WITH $source_prefix
                DETACH DELETE e
                """,
                {"source_prefix": source_prefix},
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
            "用户要求 edege-memory 使用 Neo4j 实现 Agent 长期记忆原型，目标是验证来源化固定概念锚点和动态记忆边。",
            "固定 ConceptNode 采用双层目录：Layer 0 是 80 个来源化思维原语，Layer 1 是 2300 个操作性检索坐标，二者共同组成 2380 个固定语义锚点。",
            "固定节点不是旧的 Domain/Facet/Scope 笛卡尔积，也不是运行时新增实体；每个节点都有 tradition、source_ref、cognitive_role、include_when、exclude_when 和 negative_examples。",
            "运行时输入一段会话，只能创建 MemoryEdge 和 LINKS_TO 关系，不能因为 Alice、ProjectPhoenix 或 billing_flow.py 新增概念节点。",
            "MentionIndex 保存人名、项目名、文件名、技术名等实体提及，避免实体库膨胀成概念图。",
            "检索时 query 先映射到 top-k 固定 ConceptNode，再从这些节点反查 MemoryEdge。",
            "如果多个固定概念节点命中同一条动态 MemoryEdge，就视为多节点汇合，并提高该边得分。",
            "scoring 包含概念匹配权重、命中节点数量、edge embedding 相似度、importance、recency 和 superseded penalty。",
            "评测集分为 smoke 和 paper 两层，paper suite 覆盖信息抽取、多会话推理、时间推理、知识更新和 abstention。",
            "Neo4j 里 MemoryEdge 作为带 raw_text、summary、source、confidence、importance 的动态载荷节点，模拟一条连接多个概念的超边。",
            "固定节点的来源、结论和验证写在 docs/evaluation.md，并由 scripts/evaluate_memory.py 输出结构化指标。",
        ]
        for index, text in enumerate(samples, start=1):
            db.ingest_memory(text, source=f"demo-{index}")

        query = "Neo4j Agent 长期记忆 固定来源化双层 ConceptNode 动态 MemoryEdge 实体 MentionIndex 多节点汇合 mention match"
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
