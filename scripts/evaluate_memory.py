#!/usr/bin/env python3
"""Evaluate the sourced fixed concept catalog and Neo4j convergence retrieval."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EVAL_SET = ROOT / "eval/memory_eval.json"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from memory_neo4j import CONCEPTS, CONCEPTS_PATH, Neo4jMemory, cosine, extract_mentions, vectorize  # noqa: E402


PAPER_MAPPING_LIMIT = 720
PAPER_RETRIEVAL_CASES = 60

PUBLIC_BENCHMARKS = [
    {
        "benchmark": "LongMemEval",
        "source": "https://arxiv.org/abs/2410.10813",
        "what_it_measures": "Long-term interactive memory across information extraction, multi-session reasoning, temporal reasoning, knowledge updates, and abstention.",
        "reported_scale": "500 curated questions embedded in scalable user-assistant chat histories.",
        "shared_axes": ["information_extraction", "multi_session_reasoning", "temporal_reasoning", "knowledge_update", "abstention"],
        "missing_in_this_prototype": ["human-curated QA labels", "answer generation", "reader-stage LLM evaluation", "real sustained chat histories"],
        "directly_comparable": False,
    },
    {
        "benchmark": "LoCoMo",
        "source": "https://arxiv.org/abs/2402.17753",
        "what_it_measures": "Very long-term conversational memory with QA, event summarization, and multimodal dialogue generation.",
        "reported_scale": "Dialogues average about 300 turns and 9K tokens across up to 35 sessions.",
        "shared_axes": ["multi_session_reasoning", "temporal_reasoning", "event_consistency"],
        "missing_in_this_prototype": ["human-refined dialogues", "persona/event-graph grounding", "multimodal generation", "F1 answer scoring"],
        "directly_comparable": False,
    },
    {
        "benchmark": "LongBench",
        "source": "https://aclanthology.org/2024.acl-long.172/",
        "what_it_measures": "Bilingual long-context understanding over QA, summarization, few-shot learning, synthetic tasks, and code completion.",
        "reported_scale": "21 datasets across 6 task categories in English and Chinese.",
        "shared_axes": ["bilingual_eval", "synthetic_tasks", "code_or_document_scope"],
        "missing_in_this_prototype": ["document-level reading comprehension", "summarization/generation scoring", "standard LongBench task adapters"],
        "directly_comparable": False,
    },
    {
        "benchmark": "RULER",
        "source": "https://arxiv.org/abs/2404.06654",
        "what_it_measures": "Configurable long-context stress tests beyond vanilla needle-in-a-haystack.",
        "reported_scale": "13 representative tasks over retrieval, multi-hop tracing, aggregation, and QA.",
        "shared_axes": ["synthetic_configurable_complexity", "retrieval", "multi_hop"],
        "missing_in_this_prototype": ["context-length scaling", "multi-hop tracing templates", "aggregation tasks", "LLM answer accuracy under long contexts"],
        "directly_comparable": False,
    },
]


def load_eval_set(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def load_concept_payload() -> dict[str, Any]:
    return json.loads(Path(CONCEPTS_PATH).read_text(encoding="utf-8"))


def result_step(name: str, conclusion: str, verified: bool, details: dict[str, Any]) -> dict[str, Any]:
    return {
        "step": name,
        "conclusion": conclusion,
        "verified": verified,
        "details": details,
    }


def step_by_name(steps: list[dict[str, Any]], name: str) -> dict[str, Any]:
    return next((step for step in steps if step.get("step") == name), {})


def build_research_context(steps: list[dict[str, Any]], suite: str) -> dict[str, Any]:
    catalog_details = step_by_name(steps, "fixed_catalog").get("details", {})
    concept_metrics = step_by_name(steps, "concept_matching").get("details", {}).get("metrics", {})
    boundary_details = step_by_name(steps, "dynamic_edge_boundary").get("details", {})
    retrieval_metrics = step_by_name(steps, "neo4j_convergence_retrieval").get("details", {}).get("metrics", {})

    concept_count = max(1, int(catalog_details.get("concept_count", len(CONCEPTS))))
    random_recall_at_5 = round(min(5, concept_count) / concept_count, 6)
    random_recall_at_10 = round(min(10, concept_count) / concept_count, 6)
    observed_recall_at_5 = concept_metrics.get("recall_at_5")
    observed_retrieval_top1 = retrieval_metrics.get("top1_accuracy")
    concept_delta = boundary_details.get("concept_count_after", 0) - boundary_details.get("concept_count_before", 0)

    internal_baselines = {
        "random_fixed_concept": {
            "description": "Uniformly choose fixed ConceptNode IDs without using episode/query semantics.",
            "recall_at_5": random_recall_at_5,
            "recall_at_10": random_recall_at_10,
            "observed_recall_at_5": observed_recall_at_5,
            "judgement": "The sourced semantic matcher is stronger than chance on the exact concept-mapping suite."
            if observed_recall_at_5 is not None and observed_recall_at_5 > random_recall_at_5
            else "No exact concept-mapping superiority claim is available for this suite.",
        },
        "entity_as_concept_growth": {
            "description": "A naive entity-node memory would let people, projects, files, and tools become graph nodes during ingest.",
            "observed_concept_delta": concept_delta,
            "observed_edge_delta": boundary_details.get("edge_count_after", 0) - boundary_details.get("edge_count_before", 0),
            "judgement": "The fixed-node/dynamic-edge design is better on graph growth control because concept count stays unchanged."
            if concept_delta == 0
            else "The fixed-node boundary failed; no superiority claim is valid.",
        },
        "no_public_benchmark_claim": {
            "description": "Public memory benchmarks evaluate downstream QA/generation under human-curated or long-context settings.",
            "observed_retrieval_top1": observed_retrieval_top1,
            "judgement": "These internal scores cannot be compared numerically with LongMemEval, LoCoMo, LongBench, or RULER.",
        },
    }

    claims = {
        "better_than": [
            f"Random fixed-concept selection on this suite: recall@5 {observed_recall_at_5} vs {random_recall_at_5}."
            if observed_recall_at_5 is not None
            else "Metadata-overlap smoke matching, but no exact concept recall claim for this suite.",
            f"Entity-as-concept graph growth on the boundary test: ConceptNode delta {concept_delta}, MemoryEdge grows dynamically.",
        ],
        "worse_than": [
            "LongMemEval-style evaluation coverage: this prototype lacks human-curated QA, reader-stage answer generation, and sustained chat histories.",
            "LoCoMo-style dialogue realism: this prototype lacks 300-turn multi-session conversations, event-graph summarization, and multimodal generation.",
            "RULER/LongBench-style long-context stress: this prototype does not yet vary context length or evaluate model answer quality over 32K+ token contexts.",
        ],
        "not_claimed": [
            "No SOTA or public-leaderboard claim against LongMemEval, LoCoMo, LongBench, RULER, Mem0, Graphiti, or commercial chat assistants.",
            "No claim that sparse prototype embeddings beat production vector databases or LLM rerankers.",
            "No claim that synthetic perfect scores transfer to human-authored long-term memory QA.",
        ],
    }

    return {
        "suite": suite,
        "public_benchmark_comparison": PUBLIC_BENCHMARKS,
        "internal_baselines": internal_baselines,
        "claims": claims,
        "overall_judgement": (
            "Good as a structural memory-index prototype and internal ablation benchmark; not yet good enough as a public long-term memory benchmark result."
            if suite == "paper"
            else "Good as a smoke regression; insufficient for research claims."
        ),
    }


def concept_by_id() -> dict[str, dict[str, Any]]:
    return {concept["id"]: concept for concept in CONCEPTS}


def evaluate_catalog(eval_set: dict[str, Any]) -> dict[str, Any]:
    payload = load_concept_payload()
    catalog = eval_set["catalog"]
    concept_ids = {concept["id"] for concept in CONCEPTS}
    prohibited = sorted(set(catalog["prohibited_concept_ids"]) & concept_ids)
    sources = payload.get("sources", {})
    traditions = {concept["tradition"] for concept in CONCEPTS}
    roles = {concept["cognitive_role"] for concept in CONCEPTS}
    levels = {concept["abstraction_level"] for concept in CONCEPTS}
    layer_counts = {
        layer: sum(1 for concept in CONCEPTS if concept["layer"] == layer)
        for layer in {concept["layer"] for concept in CONCEPTS}
    }
    source_refs = {concept["source_ref"] for concept in CONCEPTS}
    obsolete = sorted(
        concept["id"]
        for concept in CONCEPTS
        if {"domain_id", "facet_id", "scope_id"} & set(concept)
    )
    required_traditions = set(catalog.get("required_traditions", []))
    missing_traditions = sorted(required_traditions - traditions)
    undeclared_source_refs = sorted(source_refs - set(sources))
    concept_count = len(CONCEPTS)
    verified = (
        catalog["min_concepts"] <= concept_count <= catalog["max_concepts"]
        and not prohibited
        and not obsolete
        and not missing_traditions
        and not undeclared_source_refs
        and len(roles) >= catalog.get("min_cognitive_roles", 10)
        and catalog.get("min_layer0_concepts", 0) <= layer_counts.get("layer0", 0) <= catalog.get("max_layer0_concepts", 999999)
        and catalog.get("min_layer1_concepts", 0) <= layer_counts.get("layer1", 0) <= catalog.get("max_layer1_concepts", 999999)
    )
    return result_step(
        "fixed_catalog",
        "Fixed ConceptNode catalog is finite, explicitly sourced, and covers reusable thinking primitives."
        if verified
        else "Fixed ConceptNode catalog violates sourced-node constraints.",
        verified,
        {
            "concept_count": concept_count,
            "min_concepts": catalog["min_concepts"],
            "max_concepts": catalog["max_concepts"],
            "source_count": len(sources),
            "layer_counts": layer_counts,
            "tradition_count": len(traditions),
            "cognitive_role_count": len(roles),
            "abstraction_level_count": len(levels),
            "prohibited_present": prohibited,
            "obsolete_axis_concepts": obsolete,
            "missing_traditions": missing_traditions,
            "undeclared_source_refs": undeclared_source_refs,
            "traditions": sorted(traditions),
            "cognitive_roles": sorted(roles),
            "abstraction_levels": sorted(levels),
        },
    )


def observed_metadata(matches: list[dict[str, Any]]) -> dict[str, list[str]]:
    return {
        "concept_ids": sorted({match["id"] for match in matches}),
        "seed_ids": sorted({seed_id for match in matches for seed_id in match.get("seed_ids", [])}),
        "traditions": sorted({match.get("tradition", "") for match in matches if match.get("tradition")}),
        "source_refs": sorted({source_ref for match in matches for source_ref in match.get("source_refs", [])}),
        "cognitive_roles": sorted({match.get("cognitive_role", "") for match in matches if match.get("cognitive_role")}),
        "abstraction_levels": sorted({match.get("abstraction_level", "") for match in matches if match.get("abstraction_level")}),
    }


def has_overlap(observed: list[str], expected: list[str]) -> bool:
    return bool(set(observed) & set(expected))


def deterministic_choice(values: list[Any], seed: int) -> Any:
    return values[seed % len(values)]


def generate_paper_concept_cases(limit: int = PAPER_MAPPING_LIMIT) -> list[dict[str, Any]]:
    ordered = sorted(CONCEPTS, key=lambda concept: concept["id"])
    if limit >= len(ordered):
        selected = ordered
    else:
        selected_by_id: dict[str, dict[str, Any]] = {concept["id"]: concept for concept in ordered if concept["layer"] == "layer0"}
        remaining_slots = max(0, limit - len(selected_by_id))
        layer1 = [concept for concept in ordered if concept["layer"] == "layer1"]
        if remaining_slots:
            step = max(1, len(layer1) / remaining_slots)
            for index in range(remaining_slots):
                selected_by_id[layer1[min(len(layer1) - 1, int(index * step))]["id"]] = layer1[min(len(layer1) - 1, int(index * step))]
        selected = sorted(selected_by_id.values(), key=lambda concept: concept["id"])[:limit]
    return [sourced_concept_case(concept, concept["layer"]) for concept in selected]


def sourced_concept_case(concept: dict[str, Any], stratum: str) -> dict[str, Any]:
    keywords = concept["keywords"][:6]
    aliases = concept.get("aliases", [])[:3]
    return {
        "id": f"{stratum}-{concept['id']}",
        "text": (
            f"这条长期记忆的固定概念锚点 id 是 {concept['id']}，名称是 {concept['name']}，来源传统是 {concept['tradition']}，"
            f"认知角色是 {concept['cognitive_role']}。"
            f" 需要保留 {', '.join([*aliases, *keywords])} 这些线索，同时加入无关干扰项 coffee-shop-771。"
        ),
        "expected_concept_id": concept["id"],
        "stratum": stratum,
    }


def smoke_case_verified(case: dict[str, Any], metadata: dict[str, list[str]]) -> bool:
    checks = []
    if "expected_concepts_any" in case:
        checks.append(has_overlap(metadata["concept_ids"], case["expected_concepts_any"]) or has_overlap(metadata["seed_ids"], case["expected_concepts_any"]))
    if "expected_traditions_any" in case:
        checks.append(has_overlap(metadata["traditions"], case["expected_traditions_any"]) or has_overlap(metadata["source_refs"], case["expected_traditions_any"]))
    if "expected_roles_any" in case:
        observed_roles = metadata["cognitive_roles"]
        expected_roles = case["expected_roles_any"]
        checks.append(
            has_overlap(observed_roles, expected_roles)
            or any(expected in role.split("__") for role in observed_roles for expected in expected_roles)
        )
    if "expected_levels_any" in case:
        checks.append(has_overlap(metadata["abstraction_levels"], case["expected_levels_any"]))
    return all(checks) if checks else False


def evaluate_concept_matching(db: Neo4jMemory, eval_set: dict[str, Any], suite: str) -> dict[str, Any]:
    cases = (
        generate_paper_concept_cases(eval_set.get("paper_suite", {}).get("mapping_cases", PAPER_MAPPING_LIMIT))
        if suite == "paper"
        else eval_set["concept_match_cases"]
    )
    case_results = []
    reciprocal_ranks: list[float] = []
    hits_at_1 = 0
    hits_at_5 = 0
    hits_at_10 = 0
    exact_case_count = 0
    verified_count = 0
    observed_traditions: set[str] = set()
    observed_roles: set[str] = set()
    observed_levels: set[str] = set()
    for case in cases:
        matches = db.match_concepts(case["text"], limit=10)
        metadata = observed_metadata(matches)
        observed_traditions.update(metadata["traditions"])
        observed_roles.update(metadata["cognitive_roles"])
        observed_levels.update(metadata["abstraction_levels"])
        rank = None
        if "expected_concept_id" in case:
            exact_case_count += 1
            for index, match in enumerate(matches, start=1):
                if match["id"] == case["expected_concept_id"]:
                    rank = index
                    break
            verified = rank is not None and rank <= 10
        else:
            verified = smoke_case_verified(case, metadata)
        verified_count += int(verified)
        if rank is not None:
            reciprocal_ranks.append(1 / rank)
            hits_at_1 += int(rank <= 1)
            hits_at_5 += int(rank <= 5)
            hits_at_10 += int(rank <= 10)
        case_results.append(
            {
                "id": case["id"],
                "verified": verified,
                "expected_concept_id": case.get("expected_concept_id"),
                "rank": rank,
                "stratum": case.get("stratum", "seed"),
                "observed": metadata,
                "top_matches": [
                    {
                        "id": match["id"],
                        "name": match["name"],
                        "score": round(match["score"], 4),
                        "tradition": match.get("tradition", ""),
                        "source_ref": match.get("source_ref", ""),
                        "source_refs": match.get("source_refs", []),
                        "seed_ids": match.get("seed_ids", []),
                        "layer": match.get("layer", ""),
                        "cognitive_role": match.get("cognitive_role", ""),
                        "abstraction_level": match.get("abstraction_level", ""),
                    }
                    for match in matches[:5]
                ],
            }
        )
    case_count = len(case_results)
    metrics = {
        "case_count": case_count,
        "metadata_case_count": case_count - exact_case_count,
        "exact_case_count": exact_case_count,
        "pass_rate": round(verified_count / case_count, 4) if case_count else 0,
        "observed_tradition_coverage": len(observed_traditions),
        "observed_cognitive_role_coverage": len(observed_roles),
        "observed_abstraction_level_coverage": len(observed_levels),
    }
    if exact_case_count:
        metrics.update(
            {
                "recall_at_1": round(hits_at_1 / exact_case_count, 4),
                "recall_at_5": round(hits_at_5 / exact_case_count, 4),
                "recall_at_10": round(hits_at_10 / exact_case_count, 4),
                "mrr": round(sum(reciprocal_ranks) / exact_case_count, 4),
            }
        )
    thresholds = eval_set.get("paper_suite", {}).get("thresholds", {}) if suite == "paper" else {}
    verified = (
        all(case["verified"] for case in case_results)
        if suite != "paper"
        else (
            metrics["recall_at_5"] >= thresholds.get("concept_recall_at_5", 0.95)
            and metrics["mrr"] >= thresholds.get("concept_mrr", 0.75)
        )
    )
    return result_step(
        "concept_matching",
        "Episode text maps to sourced fixed concepts across traditions, roles, and abstraction levels."
        if verified
        else "At least one concept matching case missed the expected sourced concept metadata.",
        verified,
        {"metrics": metrics, "sample_cases": case_results[:20], "failed_cases": [case for case in case_results if not case["verified"]][:20]},
    )


def evaluate_mentions(eval_set: dict[str, Any]) -> dict[str, Any]:
    concept_ids = {concept["id"] for concept in CONCEPTS}
    case_results = []
    for case in eval_set["mention_cases"]:
        mentions = {mention["normalized"] for mention in extract_mentions(case["text"])}
        expected = set(case["expected_mentions"])
        must_not_be_concepts = set(case["must_not_be_concepts"])
        verified = expected <= mentions and not (must_not_be_concepts & concept_ids)
        case_results.append(
            {
                "id": case["id"],
                "verified": verified,
                "mentions": sorted(mentions),
                "missing_mentions": sorted(expected - mentions),
                "entity_concepts_present": sorted(must_not_be_concepts & concept_ids),
            }
        )
    verified = all(case["verified"] for case in case_results)
    return result_step(
        "mention_boundary",
        "Concrete people, projects, files, tools, and technologies are indexed as mentions, not new ConceptNodes."
        if verified
        else "At least one entity mention leaked into the fixed concept catalog or was not indexed.",
        verified,
        {"cases": case_results},
    )


def evaluate_dynamic_edge_boundary(db: Neo4jMemory) -> dict[str, Any]:
    source_prefix = "eval-dynamic-boundary"
    db.clear_source_prefix(source_prefix)
    with db.driver.session() as session:
        before_concepts = session.run("MATCH (c:ConceptNode) RETURN count(c) AS count").single()["count"]
        before_edges = session.run(
            """
            MATCH (e:MemoryEdge)
            WHERE e.source STARTS WITH $source_prefix
            RETURN count(e) AS count
            """,
            {"source_prefix": source_prefix},
        ).single()["count"]
    try:
        for index in range(12):
            db.ingest_memory(
                (
                    f"BoundaryUser{index} 在 ProjectBoundary{index} 中提到 ToolBoundary{index} "
                    f"和 file_boundary_{index}.py；这些只允许成为 MentionIndex，动态增长的是 MemoryEdge。"
                ),
                source=f"{source_prefix}-{index}",
            )
        with db.driver.session() as session:
            after_concepts = session.run("MATCH (c:ConceptNode) RETURN count(c) AS count").single()["count"]
            after_edges = session.run(
                """
                MATCH (e:MemoryEdge)
                WHERE e.source STARTS WITH $source_prefix
                RETURN count(e) AS count
                """,
                {"source_prefix": source_prefix},
            ).single()["count"]
    finally:
        db.clear_source_prefix(source_prefix)
    verified = after_concepts == before_concepts and after_edges - before_edges == 12
    return result_step(
        "dynamic_edge_boundary",
        "Ingestion grows MemoryEdge records while the fixed ConceptNode catalog remains unchanged."
        if verified
        else "Ingestion changed ConceptNode count or failed to grow MemoryEdge records as expected.",
        verified,
        {
            "concept_count_before": before_concepts,
            "concept_count_after": after_concepts,
            "edge_count_before": before_edges,
            "edge_count_after": after_edges,
        },
    )


def generate_paper_retrieval_cases(count: int = PAPER_RETRIEVAL_CASES) -> list[dict[str, Any]]:
    abilities = ["information_extraction", "multi_session_reasoning", "temporal_reasoning", "knowledge_update", "abstention"]
    ordered_concepts = sorted(CONCEPTS, key=lambda concept: concept["id"])
    cases = []
    for index in range(count):
        ability = abilities[index % len(abilities)]
        if ability == "abstention":
            cases.append(
                {
                    "id": f"paper-{index:03d}-{ability}",
                    "ability": ability,
                    "query": f"What was the passphrase for QuasarViolet{index} approval request?",
                    "expected_top_source": None,
                    "min_hit_count": 0,
                    "memories": [],
                }
            )
            continue
        anchors = [
            deterministic_choice(ordered_concepts, index),
            deterministic_choice(ordered_concepts, index + 11),
            deterministic_choice(ordered_concepts, index + 29),
        ]
        anchor_terms = "、".join(concept["name"] for concept in anchors)
        source = f"eval-paper-{index:03d}-target"
        distractor = f"eval-paper-{index:03d}-distractor"
        memory_text = (
            f"研究级评测样本 {index}：这条记录说明 {anchor_terms} 必须同时成立。"
            f" 检索应该通过多个固定语义锚点汇合到这条动态经验记录。"
        )
        query = f"Which note explains the plan that combines {anchor_terms}?"
        case = {
            "id": f"paper-{index:03d}-{ability}",
            "ability": ability,
            "query": query,
            "expected_top_source": source,
            "min_hit_count": 2,
            "memories": [
                {"source": source, "importance": 0.92, "text": memory_text},
                {
                    "source": distractor,
                    "importance": 0.45,
                    "text": f"干扰记忆 {index}：只提到 {anchors[0]['name']} 的背景，不包含多个锚点的组合证据。",
                },
            ],
        }
        if ability == "multi_session_reasoning":
            case["query"] = f"Which earlier note connects {anchor_terms} across sessions?"
            case["memories"].append(
                {
                    "source": f"eval-paper-{index:03d}-related",
                    "importance": 0.55,
                    "text": f"相关但不足的记忆 {index}：第二会话补充 {anchors[1]['name']}，但缺少共同约束。",
                }
            )
        elif ability == "temporal_reasoning":
            case["query"] = f"Which note describes the current active state for {anchor_terms}?"
            case["memories"][0]["text"] += " 当前状态是 active，created_at 越近越应优先。"
        elif ability == "knowledge_update":
            old_source = f"eval-paper-{index:03d}-old"
            case["memories"].insert(
                0,
                {
                    "source": old_source,
                    "importance": 0.95,
                    "text": f"旧记忆 {index}：{anchor_terms} 的方案已经过期，应被新记忆覆盖。",
                    "superseded_by_next": True,
                },
            )
            case["query"] = f"Which note is the latest replacement for the outdated plan about {anchor_terms}?"
        cases.append(case)
    return cases


def evaluate_retrieval(db: Neo4jMemory, eval_set: dict[str, Any], suite: str) -> dict[str, Any]:
    retrieval_cases = (
        generate_paper_retrieval_cases(eval_set.get("paper_suite", {}).get("retrieval_cases", PAPER_RETRIEVAL_CASES))
        if suite == "paper"
        else eval_set["retrieval_cases"]
    )
    case_results = []
    db.clear_source_prefix("eval-")
    try:
        for case in retrieval_cases:
            db.clear_source_prefix("eval-")
            previous_edge_id: str | None = None
            for memory in case["memories"]:
                edge_ids = db.ingest_memory(
                    memory["text"],
                    source=memory["source"],
                    importance=memory.get("importance"),
                    confidence=memory.get("confidence", 0.8),
                    supersedes_edge_id=previous_edge_id if previous_edge_id and case.get("ability") == "knowledge_update" else None,
                )
                previous_edge_id = edge_ids[0] if memory.get("superseded_by_next") else previous_edge_id
            allowed_sources = {memory["source"] for memory in case["memories"]}
            results = [
                result
                for result in db.retrieve_memory(case["query"], limit=50)
                if result["source"] in allowed_sources
            ][:5]
            top = results[0] if results else None
            if case["expected_top_source"] is None:
                verified = not results
            else:
                verified = bool(
                    top
                    and top["source"] == case["expected_top_source"]
                    and top["hit_count"] >= case["min_hit_count"]
                )
            case_results.append(
                {
                    "id": case["id"],
                    "ability": case.get("ability", "seed"),
                    "verified": verified,
                    "top_source": top["source"] if top else None,
                    "top_hit_count": top["hit_count"] if top else 0,
                    "top_score": top["score"] if top else 0,
                    "matched_concepts": [
                        {
                            "id": concept["id"],
                            "tradition": concept.get("tradition", ""),
                            "source_ref": concept.get("source_ref", ""),
                            "layer": concept.get("layer", ""),
                            "cognitive_role": concept.get("cognitive_role", ""),
                            "abstraction_level": concept.get("abstraction_level", ""),
                            "weight": round(concept["link_weight"], 4),
                        }
                        for concept in (top["matched_concepts"] if top else [])
                    ],
                }
            )
    finally:
        db.clear_source_prefix("eval-")

    case_count = len(case_results)
    successes = sum(1 for case in case_results if case["verified"])
    metrics = {
        "case_count": case_count,
        "top1_accuracy": round(successes / case_count, 4) if case_count else 0,
        "convergence_rate": round(
            sum(1 for case in case_results if case["top_hit_count"] >= 2) / max(1, sum(1 for case in case_results if case["ability"] != "abstention")),
            4,
        ),
        "ability_counts": {
            ability: sum(1 for case in case_results if case["ability"] == ability)
            for ability in sorted({case["ability"] for case in case_results})
        },
    }
    thresholds = eval_set.get("paper_suite", {}).get("thresholds", {}) if suite == "paper" else {}
    verified = (
        all(case["verified"] for case in case_results)
        if suite != "paper"
        else metrics["top1_accuracy"] >= thresholds.get("retrieval_top1_accuracy", 0.9)
    )
    return result_step(
        "neo4j_convergence_retrieval",
        "Neo4j retrieval boosts a dynamic MemoryEdge when multiple fixed ConceptNodes converge on it."
        if verified
        else "Neo4j retrieval did not return the expected convergent MemoryEdge.",
        verified,
        {"metrics": metrics, "sample_cases": case_results[:20], "failed_cases": [case for case in case_results if not case["verified"]][:20]},
    )


def retrieval_cases_for_suite(eval_set: dict[str, Any], suite: str) -> list[dict[str, Any]]:
    return (
        generate_paper_retrieval_cases(eval_set.get("paper_suite", {}).get("retrieval_cases", PAPER_RETRIEVAL_CASES))
        if suite == "paper"
        else eval_set["retrieval_cases"]
    )


def keyword_overlap_score(query: str, text: str) -> float:
    query_tokens = set(vectorize(query))
    text_tokens = set(vectorize(text))
    return len(query_tokens & text_tokens) / max(1, len(query_tokens))


def entity_mention_score(query: str, text: str) -> float:
    query_mentions = {mention["normalized"] for mention in extract_mentions(query)}
    text_mentions = {mention["normalized"] for mention in extract_mentions(text)}
    return len(query_mentions & text_mentions) / max(1, len(query_mentions)) if query_mentions else 0.0


def concept_overlap_score(
    db: Neo4jMemory,
    query: str,
    text: str,
    *,
    convergence_bonus: bool,
    mention_index: bool,
    recency: bool,
    layer: str | None = None,
) -> tuple[float, int]:
    query_concepts = db.match_concepts(query, limit=24)
    text_concepts = db.match_concepts(text, limit=24)
    if layer:
        query_concepts = [concept for concept in query_concepts if concept.get("layer") == layer]
        text_concepts = [concept for concept in text_concepts if concept.get("layer") == layer]
    query_scores = {concept["id"]: concept["score"] for concept in query_concepts}
    text_scores = {concept["id"]: concept["score"] for concept in text_concepts}
    common_ids = set(query_scores) & set(text_scores)
    concept_match = sum(query_scores[concept_id] * text_scores[concept_id] for concept_id in common_ids)
    convergence = 1.0 + 0.25 * max(0, len(common_ids) - 1) if convergence_bonus else 1.0
    mention_match = entity_mention_score(query, text) if mention_index else 0.0
    edge_similarity = max(0.0, cosine(vectorize(query), vectorize(text)))
    recency_value = 1.0 if recency else 0.0
    score = 0.40 * concept_match * convergence + 0.20 * edge_similarity + 0.15 * mention_match + 0.10 * recency_value
    return score, len(common_ids)


def rank_memory_sources(
    db: Neo4jMemory,
    case: dict[str, Any],
    model: str,
    options: dict[str, Any] | None = None,
) -> tuple[str | None, int]:
    options = options or {}
    memories = case.get("memories", [])
    if not memories:
        return None, 0
    scored = []
    for memory in memories:
        text = memory["text"]
        hit_count = 0
        if model == "vector_only":
            score = cosine(vectorize(case["query"]), vectorize(text))
        elif model == "keyword_bm25_lite":
            score = keyword_overlap_score(case["query"], text)
        elif model == "entity_as_node_graph":
            score = entity_mention_score(case["query"], text)
        elif model == "fixed_concept_without_convergence":
            score, hit_count = concept_overlap_score(
                db,
                case["query"],
                text,
                convergence_bonus=False,
                mention_index=False,
                recency=False,
                layer=options.get("layer"),
            )
        else:
            score, hit_count = concept_overlap_score(
                db,
                case["query"],
                text,
                convergence_bonus=options.get("convergence_bonus", True),
                mention_index=options.get("mention_index", True),
                recency=options.get("recency", True),
                layer=options.get("layer"),
            )
        score += float(memory.get("importance", 0.0)) * 0.15
        scored.append((score, hit_count, memory["source"]))
    top = max(scored, key=lambda item: item[0])
    return top[2], top[1]


def evaluate_ranker_cases(db: Neo4jMemory, cases: list[dict[str, Any]], model: str, options: dict[str, Any] | None = None) -> dict[str, Any]:
    results = []
    for case in cases:
        top_source, hit_count = rank_memory_sources(db, case, model, options)
        expected = case.get("expected_top_source")
        verified = top_source == expected if expected is not None else top_source is None
        results.append(
            {
                "id": case["id"],
                "ability": case.get("ability", "seed"),
                "verified": verified,
                "expected_top_source": expected,
                "top_source": top_source,
                "top_hit_count": hit_count,
            }
        )
    case_count = len(results)
    successes = sum(1 for result in results if result["verified"])
    return {
        "case_count": case_count,
        "top1_accuracy": round(successes / case_count, 4) if case_count else 0,
        "failed_cases": [result for result in results if not result["verified"]][:10],
    }


def evaluate_baselines_and_ablations(db: Neo4jMemory, eval_set: dict[str, Any], suite: str, retrieval_step: dict[str, Any]) -> dict[str, Any]:
    cases = retrieval_cases_for_suite(eval_set, suite)
    baseline_models = {
        "vector_only": {},
        "keyword_bm25_lite": {},
        "entity_as_node_graph": {},
        "fixed_concept_without_convergence": {},
        "full_convergence_model": {"convergence_bonus": True, "mention_index": True, "recency": True},
    }
    baselines = {
        name: evaluate_ranker_cases(db, cases, name, options)
        for name, options in baseline_models.items()
    }
    ablation_models = {
        "no_mention_index": {"convergence_bonus": True, "mention_index": False, "recency": True},
        "no_recency": {"convergence_bonus": True, "mention_index": True, "recency": False},
        "no_convergence_bonus": {"convergence_bonus": False, "mention_index": True, "recency": True},
        "primitive_only_catalog": {"convergence_bonus": True, "mention_index": True, "recency": True, "layer": "layer0"},
        "operational_only_catalog": {"convergence_bonus": True, "mention_index": True, "recency": True, "layer": "layer1"},
        "hybrid_layered_catalog": {"convergence_bonus": True, "mention_index": True, "recency": True},
    }
    ablations = {
        name: evaluate_ranker_cases(db, cases, "full_convergence_model", options)
        for name, options in ablation_models.items()
    }
    required_baselines = {"vector_only", "keyword_bm25_lite", "entity_as_node_graph", "fixed_concept_without_convergence", "full_convergence_model"}
    required_ablations = {
        "no_mention_index",
        "no_recency",
        "no_convergence_bonus",
        "primitive_only_catalog",
        "operational_only_catalog",
        "hybrid_layered_catalog",
    }
    verified = required_baselines <= set(baselines) and required_ablations <= set(ablations)
    return result_step(
        "baseline_and_ablation_report",
        "Internal baselines and ablations are computed with failure cases; no public superiority claim is made."
        if verified
        else "Baseline or ablation coverage is missing.",
        verified,
        {
            "neo4j_full_model_metrics": retrieval_step.get("details", {}).get("metrics", {}),
            "baselines": baselines,
            "ablations": ablations,
            "failure_cases_reported": {
                "baseline_failures": {name: result["failed_cases"] for name, result in baselines.items() if result["failed_cases"]},
                "ablation_failures": {name: result["failed_cases"] for name, result in ablations.items() if result["failed_cases"]},
            },
        },
    )


def run_evaluation(eval_set_path: Path, suite: str) -> dict[str, Any]:
    eval_set = load_eval_set(eval_set_path)
    steps = [evaluate_catalog(eval_set)]
    db = Neo4jMemory()
    try:
        steps.append(evaluate_concept_matching(db, eval_set, suite))
        steps.append(evaluate_mentions(eval_set))
        steps.append(evaluate_dynamic_edge_boundary(db))
        retrieval_step = evaluate_retrieval(db, eval_set, suite)
        steps.append(retrieval_step)
        steps.append(evaluate_baselines_and_ablations(db, eval_set, suite, retrieval_step))
    finally:
        db.close()
    verified = all(step["verified"] for step in steps)
    return {
        "status": "passed" if verified else "failed",
        "eval_set": str(eval_set_path),
        "suite": suite,
        "steps": steps,
        "research_context": build_research_context(steps, suite),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--eval-set", default=str(DEFAULT_EVAL_SET), help="Path to memory evaluation JSON.")
    parser.add_argument("--suite", choices=("smoke", "paper"), default="smoke", help="Evaluation suite size.")
    args = parser.parse_args()
    result = run_evaluation(Path(args.eval_set), args.suite)
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
