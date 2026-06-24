# Validation

Use the lightest check that proves the touched surface.

## Change-Type Matrix

| Change type | Minimum check | Escalation |
| --- | --- | --- |
| Agent entrypoint, docs, standards, CI | `python3 scripts/check_repo_harness.py` | Add `--report-json` and `--junit-out` when producing artifacts. |
| Fixed concepts taxonomy | `python3 -m json.tool concepts.fixed.json >/dev/null` and `python3 scripts/check_repo_harness.py` | Run the Neo4j demo when concept matching behavior should change. |
| Python memory logic | `python3 -m py_compile memory_neo4j.py scripts/check_repo_harness.py scripts/standard_engine.py` | Run `.venv/bin/python memory_neo4j.py` when ingest/retrieve behavior changes. |
| Neo4j runtime wiring | `docker compose up -d` and `.venv/bin/python memory_neo4j.py` | Inspect `docker compose ps` and Neo4j logs when Bolt or schema setup fails. |
| Dependency or container config | `python3 scripts/check_repo_harness.py` and `docker compose config` | Run the demo against a freshly recreated Neo4j volume when compatibility is uncertain. |

## Command Surface

- `python3 scripts/check_repo_harness.py`
- `python3 scripts/check_repo_harness.py --report-json artifacts/repo-harness.json --junit-out artifacts/repo-harness.xml`
- `python3 scripts/standard_engine.py`
- `.venv/bin/python memory_neo4j.py`

## Report Outputs

`scripts/check_repo_harness.py` writes stable JSON and JUnit XML when requested.
Human output must state whether the repository harness passed and list each
missing marker, malformed standard, or invalid taxonomy field.

## CI Gates

`.github/workflows/repo-harness.yml` runs the harness checker on changes to
agent instructions, standards, docs, scripts, taxonomy, dependencies, and CI.

## Fallback / Skip Policy

Do not describe a degraded run as full validation. If Neo4j or Docker is not
available, run the static harness and Python checks, then record that runtime
demo validation was skipped with the concrete blocker.
