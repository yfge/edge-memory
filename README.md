# edege-memory

Neo4j prototype for agent long-term memory using fixed finite concept nodes and
dynamic memory hyperedges.

## Quick Start

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
docker compose up -d
.venv/bin/python memory_neo4j.py
```

## Harness

- Agent entrypoint: `AGENTS.md`
- Validation matrix: `docs/validation.md`
- Standard catalog: `docs/standards/README.md`
- Local harness check: `python3 scripts/check_repo_harness.py`
