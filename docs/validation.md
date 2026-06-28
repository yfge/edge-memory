# Validation

Use the lightest check that proves the touched surface.

## Change-Type Matrix

| Change type | Minimum check | Escalation |
| --- | --- | --- |
| Agent entrypoint, docs, standards, CI | `python3 scripts/check_repo_harness.py` | Add `--report-json` and `--junit-out` when producing artifacts. |
| Fixed concepts taxonomy | `python3 -m json.tool concepts.fixed.json >/dev/null` and `python3 scripts/check_repo_harness.py` | Run `.venv/bin/python scripts/evaluate_memory.py --suite smoke` when concept matching behavior should change. |
| Benchmark or evaluation design | `python3 scripts/check_repo_harness.py` and `.venv/bin/python scripts/evaluate_memory.py --suite smoke` | Run `.venv/bin/python scripts/evaluate_memory.py --suite paper` and the public fixture adapters for research-grade reports. |
| Public benchmark adapter | `python3 -m unittest tests.test_public_benchmark_adapter -v` | Run the LoCoMo and LongMemEval-V2 fixture commands against Neo4j; add `--llm-reader` when answer scoring changes. |
| Python memory logic | `python3 -m py_compile memory_neo4j.py scripts/check_repo_harness.py scripts/standard_engine.py scripts/evaluate_memory.py scripts/public_benchmark_adapter.py` | Run `.venv/bin/python memory_neo4j.py` when ingest/retrieve behavior changes. |
| Neo4j runtime wiring | `docker compose up -d` and `.venv/bin/python -m unittest discover -s tests -p 'test_*.py' -v` | Run `.venv/bin/python memory_neo4j.py` when demo output is needed. |
| Full LLM + Neo4j regression | `.venv/bin/python scripts/llm_full_chain_regression.py` | Provide `--env-file` if the neighboring `ai-shifu` checkout is not in the default location. |
| Dependency or container config | `python3 scripts/check_repo_harness.py` and `docker compose config` | Run the demo against a freshly recreated Neo4j volume when compatibility is uncertain. |

## Command Surface

- `python3 scripts/check_repo_harness.py`
- `python3 scripts/check_repo_harness.py --report-json artifacts/repo-harness.json --junit-out artifacts/repo-harness.xml`
- `python3 scripts/standard_engine.py`
- `.venv/bin/python memory_neo4j.py`
- `.venv/bin/python scripts/evaluate_memory.py --suite smoke`
- `.venv/bin/python scripts/evaluate_memory.py --suite paper`
- `.venv/bin/python scripts/public_benchmark_adapter.py --benchmark locomo --data-path tests/fixtures/locomo_public_mini.json`
- `.venv/bin/python scripts/public_benchmark_adapter.py --benchmark lme-v2 --data-root tests/fixtures/lme_v2_public_mini --tier small`
- `.venv/bin/python scripts/public_benchmark_adapter.py --benchmark qmsum --data-path tests/fixtures/qmsum_public_mini.json`
- `.venv/bin/python scripts/public_benchmark_adapter.py --benchmark locomo --data-path tests/fixtures/locomo_public_mini.json --llm-reader`
- `.venv/bin/python -m unittest discover -s tests -p 'test_*.py' -v`
- `.venv/bin/python scripts/llm_full_chain_regression.py`

## Report Outputs

`scripts/check_repo_harness.py` writes stable JSON and JUnit XML when requested.
Human output must state whether the repository harness passed and list each
missing marker, malformed standard, or invalid taxonomy field.

## CI Gates

`.github/workflows/repo-harness.yml` runs the harness checker on changes to
agent instructions, standards, docs, scripts, taxonomy, evaluation data,
dependencies, and CI. CI runs the smoke benchmark and public fixture adapters;
paper benchmark output is reserved for local research-grade reports.

## Fallback / Skip Policy

Do not describe a degraded run as full validation. If Neo4j, Docker, or LLM
credentials are not available, run the static harness and Python checks, then
record exactly which runtime regression was skipped and why.
