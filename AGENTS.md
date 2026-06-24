# edege-memory Agent Guide

This file is the first-read entrypoint for agents working in this repository.
Keep durable rules here and route detail to versioned docs.

## Project Shape

- Python prototype for Neo4j-backed agent long-term memory.
- Fixed architecture concepts live in `concepts.fixed.json`.
- Runtime graph logic lives in `memory_neo4j.py`.
- Local Neo4j is provided by `docker-compose.yml`.

## Source Of Truth

- Memory model and fixed concept taxonomy: `concepts.fixed.json`.
- Validation matrix: `docs/validation.md`.
- Standard catalog: `docs/standards/README.md` and `scripts/standard_engine.py`.
- Harness entrypoint: `scripts/check_repo_harness.py`.

## Validation

Run the smallest check that matches the change:

- Harness, standards, docs, or taxonomy: `python3 scripts/check_repo_harness.py`.
- Python implementation: `python3 -m py_compile memory_neo4j.py scripts/check_repo_harness.py scripts/standard_engine.py`.
- Concept JSON edits: `python3 -m json.tool concepts.fixed.json >/dev/null`.
- Runtime retrieval behavior: `docker compose up -d` then `.venv/bin/python memory_neo4j.py`.

If validation is skipped or downgraded, record the missing prerequisite and
residual risk in the handoff or commit message.

## Change Discipline

- Keep `ConceptNode` fixed and finite; entity names belong in `MentionIndex`
  unless a standard explicitly promotes them to architecture concepts.
- Do not let example memories change the fixed taxonomy.
- Keep `MemoryEdge` dynamic; new memories should not create new concept nodes.
- Keep changes narrow and commit one logical behavior at a time.
