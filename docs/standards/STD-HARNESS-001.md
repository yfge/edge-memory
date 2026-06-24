# STD-HARNESS-001: Discoverable Repository Harness

## Intent

Agents should know what to read first, which command validates the repository
contract, and where standards live within one minute.

## Scope

- `AGENTS.md`
- `README.md`
- `docs/validation.md`
- `docs/standards/`
- `scripts/check_repo_harness.py`
- `.github/workflows/repo-harness.yml`

## Automatic Enforcement

`python3 scripts/check_repo_harness.py`

## Evidence

Harness output, optional JSON report, optional JUnit XML report, and CI job
logs from `repo-harness`.

## Repair Path

Restore the missing entrypoint, marker, standard doc, or CI invocation. Keep the
repair in the same change as the harness-affecting edit.

## Revision Trigger

Update this standard when the source-of-truth entrypoint or harness command
changes.
