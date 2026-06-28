# Standard Engine

The Standard Engine turns repeated engineering judgement into versioned
repository artifacts. It is not a service; it is the standards, checks, and
evidence that make quality decisions repeatable.

## Standard Object Shape

Every standard defines:

- `id`: stable handle used in docs and reports.
- `intent`: the judgement the standard protects.
- `scope`: files, workflows, or runtime paths covered.
- `automatic enforcement`: deterministic check, test, or review gate.
- `evidence`: output or artifact that proves the standard.
- `repair path`: how to fix a failure without routing around it.
- `revision trigger`: when repeated failures or review findings should update
  the standard.

## Active Standards

- `STD-HARNESS-001` - agent entrypoints and harness commands stay discoverable.
- `STD-MEMORY-001` - fixed concept nodes stay finite, layered, and source-grounded.
- `STD-VALIDATION-001` - validation stays layered by change type.

## Runtime Entry Points

- `python3 scripts/check_repo_harness.py`
- `python3 scripts/standard_engine.py`
