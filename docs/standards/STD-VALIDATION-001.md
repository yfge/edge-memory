# STD-VALIDATION-001: Layered Validation

## Intent

Validation should match the risk of the touched surface: docs-only changes
should not require runtime Neo4j, and memory behavior changes should not stop at
static checks.

## Scope

- `docs/validation.md`
- `scripts/check_repo_harness.py`
- `.github/workflows/repo-harness.yml`
- local commands documented in `AGENTS.md`

## Automatic Enforcement

`python3 scripts/check_repo_harness.py`

## Evidence

Command output from the matching row in `docs/validation.md`, plus JSON/JUnit
reports when CI or handoff artifacts need stable machine-readable evidence.

## Repair Path

Add or correct the missing command in `docs/validation.md`, then update
`AGENTS.md` and CI if the command becomes part of the standard gate.

## Revision Trigger

Update this standard when validation commands, runtime prerequisites, or CI
paths change.
