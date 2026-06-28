# edge-memory Agent Guide

This file is the first-read entrypoint for agents working in this repository.
Keep durable rules here and route detail to versioned docs.

## Project Shape

- Python prototype for Neo4j-backed agent long-term memory.
- Fixed layered source-grounded concept coordinates live in
  `concepts.fixed.json`.
- Runtime graph logic lives in `memory_neo4j.py`.
- Local Neo4j is provided by `docker-compose.yml`.

## Source Of Truth

- Memory model and fixed layered concept catalog: `concepts.fixed.json`.
- Evaluation design and benchmark suites: `docs/evaluation.md`.
- Public benchmark adapters and fixtures: `scripts/public_benchmark_adapter.py`
  and `tests/fixtures/`.
- Validation matrix: `docs/validation.md`.
- Standard catalog: `docs/standards/README.md` and `scripts/standard_engine.py`.
- Harness entrypoint: `scripts/check_repo_harness.py`.

## Validation

Run the smallest check that matches the change:

- Harness, standards, docs, or taxonomy: `python3 scripts/check_repo_harness.py`.
- Python implementation: `python3 -m py_compile memory_neo4j.py scripts/check_repo_harness.py scripts/standard_engine.py`.
- Concept JSON edits: `python3 -m json.tool concepts.fixed.json >/dev/null`.
- Benchmark changes: `docker compose up -d` then `.venv/bin/python scripts/evaluate_memory.py --suite smoke`.
- Research-grade benchmark changes: `docker compose up -d` then `.venv/bin/python scripts/evaluate_memory.py --suite paper`.
- Public benchmark adapter changes: `docker compose up -d`, then run the
  LoCoMo, LongMemEval-V2, and QMSum fixture commands in `docs/validation.md`.
- Runtime retrieval behavior: `docker compose up -d` then `.venv/bin/python memory_neo4j.py`.
- Neo4j integration tests: `docker compose up -d` then `.venv/bin/python -m unittest discover -s tests -p 'test_*.py' -v`.
- Full LLM + Neo4j regression: `.venv/bin/python scripts/llm_full_chain_regression.py`.

If validation is skipped or downgraded, record the missing prerequisite and
residual risk in the handoff or commit message.

## Change Discipline

- Keep `ConceptNode` fixed, finite, layered, and source-grounded; entity names
  belong in `MentionIndex`.
- Do not use implementation mechanisms such as `LINKS_TO`, vector reranking,
  or Neo4j modeling tricks as fixed concept nodes.
- Do not let example memories change the fixed taxonomy.
- Keep `MemoryEdge` dynamic; new memories should not create new concept nodes.
- Keep changes narrow and commit one logical behavior at a time.
