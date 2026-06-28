#!/usr/bin/env python3
"""Repository standard catalog for edege-memory harness checks."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Standard:
    id: str
    title: str
    owner_doc: str
    enforcement: str
    evidence: str
    repair_path: str
    revision_trigger: str


STANDARDS: dict[str, Standard] = {
    "STD-HARNESS-001": Standard(
        id="STD-HARNESS-001",
        title="Agent entrypoints and harness commands stay discoverable",
        owner_doc="docs/standards/STD-HARNESS-001.md",
        enforcement="python3 scripts/check_repo_harness.py",
        evidence="AGENTS.md, docs/validation.md, repo-harness CI output",
        repair_path="Restore the missing entrypoint, marker, standard doc, or CI invocation.",
        revision_trigger="Update when the source-of-truth entrypoint or harness command changes.",
    ),
    "STD-MEMORY-001": Standard(
        id="STD-MEMORY-001",
        title="Fixed concept nodes stay finite, layered, and source-grounded",
        owner_doc="docs/standards/STD-MEMORY-001.md",
        enforcement="python3 scripts/check_repo_harness.py",
        evidence="concepts.fixed.json layered catalog validation, paper benchmark output, and Neo4j demo output",
        repair_path="Move concrete entities to MentionIndex and keep fixed concepts layered source-grounded semantic coordinates.",
        revision_trigger="Update when the memory model or taxonomy format changes.",
    ),
    "STD-VALIDATION-001": Standard(
        id="STD-VALIDATION-001",
        title="Validation stays layered by change type",
        owner_doc="docs/standards/STD-VALIDATION-001.md",
        enforcement="python3 scripts/check_repo_harness.py",
        evidence="docs/validation.md matrix, command output, optional JSON/JUnit reports",
        repair_path="Add or correct the missing command in docs/validation.md and linked entrypoints.",
        revision_trigger="Update when validation commands, runtime prerequisites, or CI paths change.",
    ),
}


def standard_catalog_payload() -> dict[str, dict[str, str]]:
    return {
        standard_id: asdict(standard)
        for standard_id, standard in sorted(STANDARDS.items())
    }


def standard_reference(standard_id: str) -> dict[str, str]:
    standard = STANDARDS[standard_id]
    return {
        "standard_id": standard.id,
        "standard_title": standard.title,
        "standard_doc": standard.owner_doc,
        "standard_evidence": standard.evidence,
        "repair_path": standard.repair_path,
    }


def main() -> int:
    import json

    print(json.dumps(standard_catalog_payload(), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
