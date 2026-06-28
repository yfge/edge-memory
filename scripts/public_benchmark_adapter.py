#!/usr/bin/env python3
"""Run public long-term-memory benchmark fixtures through the Neo4j memory index."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sys
from typing import Any, Callable
from urllib import request


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from memory_neo4j import (  # noqa: E402
    CONCEPTS,
    Neo4jMemory,
    decode_embedding,
    extract_mentions,
    score_memory_candidate,
    vectorize,
)
from scripts.llm_full_chain_regression import choose_model, load_llm_env  # noqa: E402


ANCHOR_IDS = {concept["id"] for concept in CONCEPTS}
SYNTHETIC_TOKEN_RE = re.compile(r"\bop_[A-Za-z0-9_]+__[A-Za-z0-9_]+\b|\bqxzv[A-Za-z0-9_-]*\b", re.IGNORECASE)
WORD_TOKEN_RE = re.compile(r"\b[A-Za-z][A-Za-z0-9_]*\b")


def normalize_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        row = json.loads(line)
        if not isinstance(row, dict):
            raise ValueError(f"{path}:{line_number} must contain a JSON object")
        rows.append(row)
    return rows


def has_synthetic_anchor_tokens(query: str) -> bool:
    normalized = query.lower()
    if SYNTHETIC_TOKEN_RE.search(query):
        return True
    if "no-semantic-anchor" in normalized or "target memory" in normalized or "目标记忆" in query:
        return True
    return any(token in ANCHOR_IDS for token in WORD_TOKEN_RE.findall(query))


def ensure_public_query(query: str, case_id: str) -> None:
    if not query:
        raise ValueError(f"{case_id} has an empty query")
    if has_synthetic_anchor_tokens(query):
        raise ValueError(f"{case_id} query contains synthetic concept-anchor tokens: {query}")


def as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def locomo_source(sample_id: str, dia_id: Any) -> str:
    return f"locomo:{sample_id}:{normalize_text(dia_id)}"


def flatten_locomo_turns(sample: dict[str, Any]) -> list[dict[str, Any]]:
    sample_id = normalize_text(sample.get("sample_id") or sample.get("id") or "sample")
    turns: list[dict[str, Any]] = []
    conversation = sample.get("conversation")
    if isinstance(conversation, dict):
        session_rows = []
        for key in sorted(conversation, key=lambda item: int(item.split("_")[1]) if item.startswith("session_") and item.split("_")[1].isdigit() else 999999):
            if not re.fullmatch(r"session_\d+", key):
                continue
            session_rows.append(
                {
                    "session_id": key,
                    "date_time": conversation.get(f"{key}_date_time", ""),
                    "dialogue": conversation.get(key, []),
                }
            )
    else:
        session_rows = as_list(conversation)
    for session_index, session in enumerate(session_rows, start=1):
        if not isinstance(session, dict):
            continue
        session_id = normalize_text(session.get("session_id") or session.get("date_time") or f"s{session_index}")
        dialogue = session.get("dialogue") or session.get("turns") or session.get("messages") or []
        for turn_index, turn in enumerate(as_list(dialogue), start=1):
            if not isinstance(turn, dict):
                continue
            dia_id = normalize_text(
                turn.get("dia_id")
                or turn.get("turn_id")
                or turn.get("message_id")
                or f"{session_id}-{turn_index}"
            )
            text = normalize_text(turn.get("text") or turn.get("content") or turn.get("utterance"))
            if not text:
                continue
            speaker = normalize_text(turn.get("speaker") or turn.get("role"))
            turns.append(
                {
                    "episode_id": dia_id,
                    "source": locomo_source(sample_id, dia_id),
                    "text": f"{speaker}: {text}" if speaker else text,
                    "metadata": {
                        "sample_id": sample_id,
                        "session_id": session_id,
                        "date_time": normalize_text(session.get("date_time")),
                        "speaker": speaker,
                    },
                }
            )
    return turns


def normalize_evidence_sources_locomo(sample_id: str, evidence: Any) -> list[str]:
    sources: list[str] = []
    for item in as_list(evidence):
        if isinstance(item, dict):
            item = item.get("dia_id") or item.get("turn_id") or item.get("message_id") or item.get("id")
        item_text = normalize_text(item)
        if not item_text:
            continue
        sources.append(item_text if item_text.startswith("locomo:") else locomo_source(sample_id, item_text))
    return sorted(dict.fromkeys(sources))


def load_locomo_cases(path: Path, max_cases: int | None = None) -> list[dict[str, Any]]:
    payload = read_json(path)
    samples = payload.get("data", payload.get("samples", [])) if isinstance(payload, dict) else payload
    cases: list[dict[str, Any]] = []
    for sample in samples:
        if not isinstance(sample, dict):
            continue
        sample_id = normalize_text(sample.get("sample_id") or sample.get("id") or f"sample-{len(cases) + 1}")
        episodes = flatten_locomo_turns(sample)
        for qa_index, qa in enumerate(as_list(sample.get("qa") or sample.get("questions")), start=1):
            if not isinstance(qa, dict):
                continue
            question = normalize_text(qa.get("question"))
            qa_id = normalize_text(qa.get("qa_id") or qa.get("question_id") or f"q{qa_index}")
            case_id = f"{sample_id}::{qa_id}"
            ensure_public_query(question, case_id)
            cases.append(
                {
                    "benchmark": "locomo",
                    "case_id": case_id,
                    "query": question,
                    "expected_answer": normalize_text(qa.get("answer")),
                    "ability": normalize_text(qa.get("category") or qa.get("question_type") or "unknown"),
                    "evidence_sources": normalize_evidence_sources_locomo(sample_id, qa.get("evidence")),
                    "episodes": episodes,
                    "source_schema": "LoCoMo sample.conversation[].dialogue[] + sample.qa[]",
                }
            )
            if max_cases and len(cases) >= max_cases:
                return cases
    return cases


def load_haystack_index(data_root: Path, tier: str) -> dict[str, dict[str, Any]]:
    path = data_root / "haystacks" / f"lme_v2_{tier}.json"
    if not path.exists():
        return {}
    payload = read_json(path)
    index: dict[str, dict[str, Any]] = {}
    if isinstance(payload, dict):
        iterable = payload.items()
        for key, value in iterable:
            if isinstance(value, dict):
                question_id = normalize_text(value.get("question_id") or key)
                index[question_id] = value
    elif isinstance(payload, list):
        for row in payload:
            if isinstance(row, dict):
                question_id = normalize_text(row.get("question_id") or row.get("id"))
                if question_id:
                    index[question_id] = row
    return index


def trajectory_id(row: dict[str, Any]) -> str:
    return normalize_text(row.get("trajectory_id") or row.get("id") or row.get("session_id"))


def question_trajectory_ids(question: dict[str, Any], haystack: dict[str, Any] | None) -> list[str]:
    candidates = (
        question.get("trajectory_ids")
        or question.get("haystack_trajectory_ids")
        or question.get("haystack_session_ids")
        or (haystack or {}).get("trajectory_ids")
        or (haystack or {}).get("haystack_trajectory_ids")
        or (haystack or {}).get("haystack_session_ids")
        or []
    )
    return [normalize_text(item) for item in as_list(candidates) if normalize_text(item)]


def flatten_trajectory_messages(question_id: str, trajectory: dict[str, Any]) -> list[dict[str, Any]]:
    tid = trajectory_id(trajectory)
    messages = (
        trajectory.get("messages")
        or trajectory.get("turns")
        or trajectory.get("steps")
        or trajectory.get("trajectory")
        or []
    )
    episodes: list[dict[str, Any]] = []
    for index, message in enumerate(as_list(messages), start=1):
        if not isinstance(message, dict):
            continue
        message_id = normalize_text(
            message.get("message_id")
            or message.get("turn_id")
            or message.get("step_id")
            or message.get("id")
            or f"turn-{index}"
        )
        text = normalize_text(message.get("content") or message.get("text") or message.get("observation"))
        if not text:
            continue
        role = normalize_text(message.get("role") or message.get("speaker") or message.get("actor"))
        episodes.append(
            {
                "episode_id": f"{tid}:{message_id}",
                "source": f"longmemeval-v2:{question_id}:{tid}:{message_id}",
                "text": f"{role}: {text}" if role else text,
                "metadata": {
                    "question_id": question_id,
                    "trajectory_id": tid,
                    "message_id": message_id,
                    "role": role,
                },
            }
        )
    return episodes


def normalize_evidence_sources_lme_v2(question_id: str, evidence: Any) -> list[str]:
    sources: list[str] = []
    for item in as_list(evidence):
        if isinstance(item, dict):
            trajectory = normalize_text(item.get("trajectory_id") or item.get("session_id"))
            turn = normalize_text(item.get("message_id") or item.get("turn_id") or item.get("step_id"))
        else:
            parts = normalize_text(item).split(":")
            trajectory = parts[0] if parts else ""
            turn = parts[1] if len(parts) > 1 else ""
        if trajectory and turn:
            sources.append(f"longmemeval-v2:{question_id}:{trajectory}:{turn}")
    return sorted(dict.fromkeys(sources))


def qmsum_source(meeting_id: str, turn_index: int) -> str:
    return f"qmsum:{meeting_id}:turn-{turn_index}"


def flatten_qmsum_transcript(meeting_id: str, sample: dict[str, Any]) -> list[dict[str, Any]]:
    episodes: list[dict[str, Any]] = []
    for turn_index, turn in enumerate(as_list(sample.get("meeting_transcripts"))):
        if not isinstance(turn, dict):
            continue
        content = normalize_text(turn.get("content") or turn.get("text") or turn.get("utterance"))
        if not content:
            continue
        speaker = normalize_text(turn.get("speaker") or turn.get("role"))
        episodes.append(
            {
                "episode_id": f"turn-{turn_index}",
                "source": qmsum_source(meeting_id, turn_index),
                "text": f"{speaker}: {content}" if speaker else content,
                "metadata": {"meeting_id": meeting_id, "turn_index": turn_index, "speaker": speaker},
            }
        )
    return episodes


def normalize_evidence_sources_qmsum(meeting_id: str, spans: Any, episode_count: int) -> list[str]:
    sources: list[str] = []
    for span in as_list(spans):
        if not isinstance(span, (list, tuple)) or len(span) < 2:
            continue
        try:
            start, end = int(span[0]), int(span[1])
        except (TypeError, ValueError):
            continue
        if start > end:
            start, end = end, start
        for turn_index in range(max(0, start), min(episode_count - 1, end) + 1):
            sources.append(qmsum_source(meeting_id, turn_index))
    return sorted(dict.fromkeys(sources))


def iter_qmsum_samples(path: Path) -> list[tuple[str, dict[str, Any]]]:
    paths = sorted(path.rglob("*.json")) if path.is_dir() else [path]
    samples: list[tuple[str, dict[str, Any]]] = []
    for item in paths:
        payload = read_json(item)
        rows = payload if isinstance(payload, list) else [payload]
        for index, sample in enumerate(rows, start=1):
            if isinstance(sample, dict):
                meeting_id = normalize_text(sample.get("meeting_id") or sample.get("id") or item.stem)
                if len(rows) > 1:
                    meeting_id = f"{meeting_id}-{index}"
                samples.append((meeting_id, sample))
    return samples


def load_qmsum_cases(path: Path, max_cases: int | None = None) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    for meeting_id, sample in iter_qmsum_samples(path):
        episodes = flatten_qmsum_transcript(meeting_id, sample)
        for ability, rows in (
            ("general_query", sample.get("general_query_list")),
            ("specific_query", sample.get("specific_query_list")),
        ):
            for query_index, query_row in enumerate(as_list(rows), start=1):
                if not isinstance(query_row, dict):
                    continue
                query = normalize_text(query_row.get("query"))
                case_id = f"{meeting_id}::{ability}-{query_index}"
                ensure_public_query(query, case_id)
                cases.append(
                    {
                        "benchmark": "qmsum",
                        "case_id": case_id,
                        "query": query,
                        "expected_answer": normalize_text(query_row.get("answer")),
                        "ability": ability,
                        "evidence_sources": normalize_evidence_sources_qmsum(
                            meeting_id,
                            query_row.get("relevant_text_span"),
                            len(episodes),
                        ),
                        "episodes": episodes,
                        "source_schema": "QMSum meeting_transcripts[] + general_query_list[] + specific_query_list[].relevant_text_span",
                    }
                )
                if max_cases and len(cases) >= max_cases:
                    return cases
    return cases


def load_longmemeval_v2_cases(data_root: Path, tier: str = "small", max_cases: int | None = None) -> list[dict[str, Any]]:
    questions_path = data_root / "questions.jsonl"
    trajectories_path = data_root / "trajectories.jsonl"
    if not questions_path.exists():
        raise FileNotFoundError(f"Missing LongMemEval-V2 questions file: {questions_path}")
    if not trajectories_path.exists():
        raise FileNotFoundError(f"Missing LongMemEval-V2 trajectories file: {trajectories_path}")

    trajectories = {trajectory_id(row): row for row in read_jsonl(trajectories_path)}
    haystack_index = load_haystack_index(data_root, tier)
    cases: list[dict[str, Any]] = []
    for question in read_jsonl(questions_path):
        question_id = normalize_text(question.get("question_id") or question.get("id") or f"q{len(cases) + 1}")
        haystack = haystack_index.get(question_id)
        tids = question_trajectory_ids(question, haystack)
        episodes: list[dict[str, Any]] = []
        for tid in tids:
            trajectory = trajectories.get(tid)
            if trajectory is None:
                continue
            episodes.extend(flatten_trajectory_messages(question_id, trajectory))
        query = normalize_text(question.get("question") or question.get("query"))
        ensure_public_query(query, question_id)
        cases.append(
            {
                "benchmark": "longmemeval-v2",
                "case_id": question_id,
                "query": query,
                "expected_answer": normalize_text(question.get("answer") or question.get("expected_answer")),
                "ability": normalize_text(question.get("ability") or question.get("question_type") or question.get("category") or "unknown"),
                "evidence_sources": normalize_evidence_sources_lme_v2(
                    question_id,
                    question.get("evidence") or question.get("evidence_ids") or question.get("answer_evidence"),
                ),
                "episodes": episodes,
                "source_schema": "LongMemEval-V2 questions.jsonl + trajectories.jsonl + haystacks/lme_v2_<tier>.json",
            }
        )
        if max_cases and len(cases) >= max_cases:
            return cases
    return cases


Ranker = Callable[[dict[str, Any]], list[dict[str, Any]]]
Reader = Callable[[dict[str, Any], list[dict[str, Any]]], dict[str, Any]]


def first_evidence_rank(results: list[dict[str, Any]], expected_sources: set[str], top_k: int) -> int | None:
    for rank, result in enumerate(results[:top_k], start=1):
        if normalize_text(result.get("source")) in expected_sources:
            return rank
    return None


def normalize_answer(value: str) -> str:
    return " ".join(re.findall(r"[\w]+", value.lower()))


def exact_or_contained_answer(generated: str, expected: str) -> bool:
    generated_norm = normalize_answer(generated)
    expected_norm = normalize_answer(expected)
    return bool(expected_norm) and (generated_norm == expected_norm or expected_norm in generated_norm)


def evaluate_public_cases(
    cases: list[dict[str, Any]],
    ranker: Ranker,
    top_k: int = 5,
    reader: Reader | None = None,
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    ability_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    benchmark_names = sorted({case.get("benchmark", "unknown") for case in cases})
    for case in cases:
        results = ranker(case)
        expected_sources = set(case.get("evidence_sources", []))
        rank = first_evidence_rank(results, expected_sources, top_k) if expected_sources else None
        top_source = normalize_text(results[0].get("source")) if results else None
        reader_result = reader(case, results[:top_k]) if reader else None
        row = {
            "case_id": case["case_id"],
            "benchmark": case.get("benchmark", "unknown"),
            "ability": case.get("ability", "unknown"),
            "query": case["query"],
            "expected_sources": sorted(expected_sources),
            "top_source": top_source,
            "evidence_rank": rank,
            "hit_at_1": rank == 1,
            "hit_at_k": rank is not None,
            "labelled": bool(expected_sources),
            "top_results": results[:top_k],
        }
        if reader_result is not None:
            expected_answer = normalize_text(case.get("expected_answer"))
            generated_answer = normalize_text(reader_result.get("answer"))
            row["reader"] = {
                **reader_result,
                "exact_or_contained": exact_or_contained_answer(generated_answer, expected_answer),
                "expected_answer": expected_answer,
            }
        rows.append(row)
        ability_rows[row["ability"]].append(row)

    labelled = [row for row in rows if row["labelled"]]
    denominator = len(labelled)

    def metric(subset: list[dict[str, Any]]) -> dict[str, Any]:
        subset_labelled = [row for row in subset if row["labelled"]]
        count = len(subset_labelled)
        reader_rows = [row for row in subset if row.get("reader")]
        result = {
            "case_count": len(subset),
            "labelled_case_count": count,
            "evidence_recall_at_1": round(sum(row["hit_at_1"] for row in subset_labelled) / count, 4) if count else 0.0,
            f"evidence_recall_at_{top_k}": round(sum(row["hit_at_k"] for row in subset_labelled) / count, 4) if count else 0.0,
            f"hit_rate_at_{top_k}": round(sum(row["hit_at_k"] for row in subset_labelled) / count, 4) if count else 0.0,
            "mrr": round(sum(1 / row["evidence_rank"] for row in subset_labelled if row["evidence_rank"]) / count, 4) if count else 0.0,
        }
        if reader_rows:
            result.update(
                {
                    "reader_case_count": len(reader_rows),
                    "reader_answer_accuracy": round(
                        sum(bool(row["reader"].get("is_correct")) for row in reader_rows) / len(reader_rows),
                        4,
                    ),
                    "reader_exact_or_contained": round(
                        sum(bool(row["reader"].get("exact_or_contained")) for row in reader_rows) / len(reader_rows),
                        4,
                    ),
                }
            )
        return result

    metrics = metric(rows)
    return {
        "status": "completed",
        "benchmark": benchmark_names[0] if len(benchmark_names) == 1 else "mixed",
        "case_count": len(cases),
        "labelled_case_count": denominator,
        "metrics": metrics,
        "ability_breakdown": {ability: metric(items) for ability, items in sorted(ability_rows.items())},
        "failed_cases": [
            {
                "case_id": row["case_id"],
                "ability": row["ability"],
                "query": row["query"],
                "expected_sources": row["expected_sources"],
                "top_source": row["top_source"],
            }
            for row in rows
            if row["labelled"] and not row["hit_at_k"]
        ][:20],
        "reader_failed_cases": [
            {
                "case_id": row["case_id"],
                "ability": row["ability"],
                "query": row["query"],
                "expected_answer": row["reader"].get("expected_answer"),
                "answer": row["reader"].get("answer"),
                "judge_reason": row["reader"].get("judge_reason"),
            }
            for row in rows
            if row.get("reader") and not row["reader"].get("is_correct")
        ][:20],
        "case_results": rows,
    }


def build_neo4j_ranker(cases: list[dict[str, Any]], top_k: int) -> tuple[Neo4jMemory, Ranker, dict[str, Any]]:
    db = Neo4jMemory()
    prefixes = sorted({f"{case['benchmark']}:" for case in cases})
    for prefix in prefixes:
        db.clear_source_prefix(prefix)

    seen_sources: set[str] = set()
    ingested = 0
    for case in cases:
        for episode in case.get("episodes", []):
            source = episode["source"]
            if source in seen_sources:
                continue
            seen_sources.add(source)
            db.ingest_memory(episode["text"], source=source)
            ingested += 1

    with db.driver.session() as session:
        rows = session.run(
            """
            MATCH (e:MemoryEdge)
            WHERE e.source IN $sources
            OPTIONAL MATCH (e)-[link:LINKS_TO]->(c:ConceptNode)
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
            }) AS linked_concepts
            OPTIONAL MATCH (e)-[:MENTIONS]->(m:MentionIndex)
            WITH e, linked_concepts, collect(DISTINCT m.normalized) AS mentions
            OPTIONAL MATCH (newer:MemoryEdge)
            WHERE newer.supersedes_edge_id = e.id
            WITH e, linked_concepts, mentions, count(newer) > 0 AS is_superseded
            RETURN e, linked_concepts, mentions, is_superseded
            """,
            {"sources": sorted(seen_sources)},
        ).data()

    edges_by_source: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        edge = dict(row["e"])
        links = [link for link in row.get("linked_concepts", []) if link.get("id")]
        edge_payload = {
            "id": edge["id"],
            "raw_text": edge["raw_text"],
            "summary": edge["summary"],
            "source": edge["source"],
            "created_at": edge["created_at"],
            "importance": edge["importance"],
            "embedding": decode_embedding(edge["embedding"]),
            "linked_concepts": links,
            "mentions": set(row.get("mentions", [])),
            "is_superseded": row.get("is_superseded", False),
        }
        edges_by_source[edge["source"]].append(edge_payload)

    def ranker(case: dict[str, Any]) -> list[dict[str, Any]]:
        case_sources = {episode["source"] for episode in case.get("episodes", [])} or seen_sources
        query_vector = vectorize(case["query"])
        query_concepts = db.match_concepts(case["query"], limit=12)
        if not query_concepts:
            return []
        concept_score_by_id = {concept["id"]: concept["score"] for concept in query_concepts}
        query_mentions = {mention["normalized"] for mention in extract_mentions(case["query"])}
        ranked: list[dict[str, Any]] = []
        for source in case_sources:
            for edge in edges_by_source.get(source, []):
                matched_concepts = [
                    {**concept, "query_weight": concept_score_by_id[concept["id"]]}
                    for concept in edge["linked_concepts"]
                    if concept["id"] in concept_score_by_id
                ]
                if not matched_concepts:
                    continue
                mention_match = len(query_mentions & edge["mentions"]) / max(1, len(query_mentions)) if query_mentions else 0.0
                score_parts = score_memory_candidate(
                    query_vector=query_vector,
                    edge_embedding=edge["embedding"],
                    matched_concepts=matched_concepts,
                    mention_match=mention_match,
                    importance=edge["importance"],
                    created_at=edge["created_at"],
                    is_superseded=edge["is_superseded"],
                )
                ranked.append(
                    {
                        "source": edge["source"],
                        "score": score_parts["score"],
                        "hit_count": score_parts["hit_count"],
                        "summary": edge["summary"],
                        "raw_text": edge["raw_text"],
                        "created_at": edge["created_at"],
                        "matched_concepts": [
                            {
                                "id": concept["id"],
                                "name": concept["name"],
                                "weight": round(concept["link_weight"], 4),
                            }
                            for concept in matched_concepts
                        ],
                    }
                )
        return sorted(
            ranked,
            key=lambda item: item["score"],
            reverse=True,
        )[:top_k]

    return db, ranker, {
        "ingested_episode_count": ingested,
        "cached_edge_count": sum(len(edges) for edges in edges_by_source.values()),
        "cleared_source_prefixes": prefixes,
    }


def call_openai_chat(env: dict[str, str], messages: list[dict[str, str]], max_tokens: int = 240) -> str:
    api_key = env.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is missing; set it or provide --env-file from ai-shifu")
    base_url = env.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    payload = {
        "model": choose_model(env),
        "messages": messages,
        "temperature": 0,
        "max_tokens": max_tokens,
    }
    req = request.Request(
        f"{base_url}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with request.urlopen(req, timeout=60) as response:
        data = json.loads(response.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"].strip()


def parse_json_object(text: str) -> dict[str, Any]:
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            raise
        value = json.loads(match.group(0))
    if not isinstance(value, dict):
        raise ValueError("LLM response must be a JSON object")
    return value


def build_llm_reader(env: dict[str, str]) -> Reader:
    def reader(case: dict[str, Any], top_results: list[dict[str, Any]]) -> dict[str, Any]:
        evidence = [
            {
                "source": result.get("source", ""),
                "text": result.get("raw_text") or result.get("summary") or "",
            }
            for result in top_results
        ]
        answer_text = call_openai_chat(
            env,
            [
                {
                    "role": "system",
                    "content": (
                        "Answer the user question using only the supplied memory evidence. "
                        "If the evidence is insufficient, answer UNKNOWN. "
                        "Return strict JSON with keys answer and cited_sources."
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "question": case["query"],
                            "memory_evidence": evidence,
                        },
                        ensure_ascii=False,
                    ),
                },
            ],
            max_tokens=260,
        )
        answer_payload = parse_json_object(answer_text)
        answer = normalize_text(answer_payload.get("answer"))
        judge_text = call_openai_chat(
            env,
            [
                {
                    "role": "system",
                    "content": (
                        "You judge whether a generated answer is semantically correct. "
                        "Ignore wording differences. Return strict JSON with keys is_correct and reason."
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "question": case["query"],
                            "expected_answer": case.get("expected_answer", ""),
                            "generated_answer": answer,
                        },
                        ensure_ascii=False,
                    ),
                },
            ],
            max_tokens=180,
        )
        judge_payload = parse_json_object(judge_text)
        return {
            "answer": answer,
            "cited_sources": answer_payload.get("cited_sources", []),
            "is_correct": bool(judge_payload.get("is_correct")),
            "judge_reason": normalize_text(judge_payload.get("reason")),
        }

    return reader


def run_public_benchmark(
    cases: list[dict[str, Any]],
    *,
    top_k: int = 5,
    use_neo4j: bool = True,
    llm_reader: bool = False,
    env_file: str | None = None,
) -> dict[str, Any]:
    reader: Reader | None = None
    env: dict[str, str] | None = None
    loaded_env = None
    if llm_reader:
        env, loaded_env = load_llm_env(env_file)
        reader = build_llm_reader(env)
    if not use_neo4j:
        result = evaluate_public_cases(cases, ranker=lambda _case: [], top_k=top_k, reader=reader)
        if llm_reader:
            result["llm_reader"] = {"enabled": True, "env_file": str(loaded_env) if loaded_env else None}
        return result
    db, ranker, ingest_report = build_neo4j_ranker(cases, top_k)
    try:
        result = evaluate_public_cases(cases, ranker=ranker, top_k=top_k, reader=reader)
    finally:
        db.close()
    result["ingestion"] = ingest_report
    result["source_schema"] = sorted({case.get("source_schema", "") for case in cases if case.get("source_schema")})
    if llm_reader:
        result["llm_reader"] = {
            "enabled": True,
            "env_file": str(loaded_env) if loaded_env else None,
            "model": choose_model(env or {}),
        }
    return result


def load_cases_from_args(args: argparse.Namespace) -> list[dict[str, Any]]:
    if args.benchmark == "locomo":
        if not args.data_path:
            raise SystemExit("--data-path is required for --benchmark locomo")
        return load_locomo_cases(Path(args.data_path), max_cases=args.max_cases)
    if args.benchmark == "lme-v2":
        if not args.data_root:
            raise SystemExit("--data-root is required for --benchmark lme-v2")
        return load_longmemeval_v2_cases(Path(args.data_root), tier=args.tier, max_cases=args.max_cases)
    if args.benchmark == "qmsum":
        if not args.data_path:
            raise SystemExit("--data-path is required for --benchmark qmsum")
        return load_qmsum_cases(Path(args.data_path), max_cases=args.max_cases)
    raise SystemExit(f"Unsupported benchmark: {args.benchmark}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", choices=("locomo", "lme-v2", "qmsum"), required=True)
    parser.add_argument("--data-path", help="LoCoMo JSON path or QMSum JSON/directory path.")
    parser.add_argument("--data-root", help="LongMemEval-V2 data root containing questions.jsonl and trajectories.jsonl.")
    parser.add_argument("--tier", default="small", help="LongMemEval-V2 haystack tier, e.g. small or medium.")
    parser.add_argument("--max-cases", type=int, help="Limit cases for local regression.")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--output-json", help="Optional path for the metrics JSON.")
    parser.add_argument("--no-neo4j", action="store_true", help="Only validate parsing; do not ingest/retrieve with Neo4j.")
    parser.add_argument("--llm-reader", action="store_true", help="Use an LLM reader and LLM judge to score generated answers.")
    parser.add_argument("--env-file", help="Optional ai-shifu .env file to load for LLM reader.")
    args = parser.parse_args()

    cases = load_cases_from_args(args)
    result = run_public_benchmark(
        cases,
        top_k=args.top_k,
        use_neo4j=not args.no_neo4j,
        llm_reader=args.llm_reader,
        env_file=args.env_file,
    )
    output = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True)
    if args.output_json:
        Path(args.output_json).write_text(output + "\n", encoding="utf-8")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
