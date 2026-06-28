#!/usr/bin/env python3
"""Run an LLM + Neo4j end-to-end regression without committing secrets."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from urllib import request


ROOT = Path(__file__).resolve().parents[1]
AI_SHIFU_ENV_CANDIDATES = (
    ROOT.parent / "ai-shifu" / "src/api/.env",
    ROOT.parent / "ai-shifu" / "docker/.env",
    Path("/Users/geyunfei/dev/yfge/ai-shifu/src/api/.env"),
    Path("/Users/geyunfei/dev/yfge/ai-shifu/docker/.env"),
)


def parse_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        value = value.strip().strip('"').strip("'")
        if value:
            values[name.strip()] = value
    return values


def load_llm_env(explicit_env_file: str | None = None) -> tuple[dict[str, str], Path | None]:
    merged = dict(os.environ)
    candidates = [Path(explicit_env_file)] if explicit_env_file else list(AI_SHIFU_ENV_CANDIDATES)
    for candidate in candidates:
        if candidate.exists():
            values = parse_env_file(candidate)
            merged = {**values, **os.environ}
            return merged, candidate
    return merged, None


def choose_model(env: dict[str, str]) -> str:
    for key in ("EDEGE_LLM_MODEL", "OPENAI_MODEL"):
        value = env.get(key)
        if value:
            return value
    return "gpt-4o-mini"


def call_openai_compatible_chat(env: dict[str, str], prompt: str) -> str:
    api_key = env.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is missing; set it or provide --env-file from ai-shifu")
    base_url = env.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    payload = {
        "model": choose_model(env),
        "messages": [
            {
                "role": "system",
                "content": "Return one concise Chinese sentence. Do not include markdown. Preserve requested English anchor terms exactly.",
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0,
        "max_tokens": 120,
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
    with request.urlopen(req, timeout=45) as response:
        data = json.loads(response.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"].strip()


def run_regression(env_file: str | None = None) -> dict[str, object]:
    sys.path.insert(0, str(ROOT))
    from memory_neo4j import Neo4jMemory

    env, loaded_env = load_llm_env(env_file)
    prompt = (
        "总结一个 Agent 长期记忆研究原型：固定有限且有来源的双层 ConceptNode 作为语义坐标，"
        "运行时只动态增长 MemoryEdge，实体名称进入 MentionIndex，检索时多个概念锚点汇合到同一条边，"
        "并通过来源、时效、重要性和 mention match 排序。"
        "必须原样包含这些锚点词：Episodic Memory、Semantic Memory、Evidence、MentionIndex、Multi-Anchor Convergence。"
    )
    llm_text = call_openai_compatible_chat(env, prompt)
    if not any(marker in llm_text for marker in ("ConceptNode", "MemoryEdge", "概念", "记忆")):
        raise AssertionError("LLM response did not mention graph memory concepts")

    db = Neo4jMemory()
    try:
        db.clear_source_prefix("llm-regression")
        db.ingest_memory(llm_text, source="llm-regression", confidence=0.9, importance=0.9)
        results = db.retrieve_memory(
            "Episodic Memory Semantic Memory Evidence MentionIndex Multi-Anchor Convergence 固定来源化双层概念节点 动态记忆边 实体索引",
            limit=3,
        )
    finally:
        try:
            db.clear_source_prefix("llm-regression")
        finally:
            db.close()

    if not results:
        raise AssertionError("retrieve_memory returned no results after LLM ingest")
    if results[0]["hit_count"] < 2:
        raise AssertionError(f"expected multi-concept convergence, got hit_count={results[0]['hit_count']}")
    return {
        "status": "passed",
        "env_file": str(loaded_env) if loaded_env else None,
        "llm_text_length": len(llm_text),
        "top_score": results[0]["score"],
        "top_hit_count": results[0]["hit_count"],
        "top_matched_concepts": [concept["id"] for concept in results[0]["matched_concepts"]],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", help="Optional ai-shifu .env file to load.")
    args = parser.parse_args()
    result = run_regression(args.env_file)
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
