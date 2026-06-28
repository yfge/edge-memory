#!/usr/bin/env python3
"""Validate the repository's harness and standard-engine layout."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import json
from pathlib import Path
import sys
from xml.sax.saxutils import escape


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from standard_engine import STANDARDS, standard_catalog_payload  # noqa: E402


ROOT = SCRIPT_DIR.parent
STANDARD_HEADINGS = (
    "## Intent",
    "## Scope",
    "## Automatic Enforcement",
    "## Evidence",
    "## Repair Path",
    "## Revision Trigger",
)


@dataclass(frozen=True)
class FileRequirement:
    relative_path: str
    markers: tuple[str, ...]


REQUIRED_FILES = (
    FileRequirement(
        "AGENTS.md",
        (
            "## Project Shape",
            "## Source Of Truth",
            "## Validation",
            "## Change Discipline",
        ),
    ),
    FileRequirement(
        "README.md",
        (
            "README.zh-CN.md",
            "AGENTS.md",
            "docs/validation.md",
            "scripts/check_repo_harness.py",
        ),
    ),
    FileRequirement(
        "README.zh-CN.md",
        (
            "README.md",
            "Neo4j",
            "MemoryEdge",
            "全链路",
        ),
    ),
    FileRequirement(
        "docs/validation.md",
        (
            "## Change-Type Matrix",
            "## Command Surface",
            "## Report Outputs",
            "## CI Gates",
            "## Fallback / Skip Policy",
        ),
    ),
    FileRequirement(
        "docs/evaluation.md",
        (
            "## Benchmark Basis",
            "## Fixed Node Derivation",
            "## Public Benchmark Adapters",
            "## Validation Steps",
        ),
    ),
    FileRequirement(
        "docs/research_report.md",
        (
            "## Benchmark Comparison",
            "## Better Than",
            "## Worse Than",
            "## Not Claimed",
        ),
    ),
    FileRequirement(
        "docs/standards/README.md",
        (
            "## Standard Object Shape",
            "## Active Standards",
            "## Runtime Entry Points",
        ),
    ),
    FileRequirement(
        "scripts/check_repo_harness.py",
        (
            "validate_repo",
            "check_concepts_taxonomy",
            "write_junit_report",
        ),
    ),
    FileRequirement(
        "scripts/standard_engine.py",
        (
            "STANDARDS",
            "standard_catalog_payload",
            "standard_reference",
        ),
    ),
    FileRequirement(
        ".github/workflows/repo-harness.yml",
        (
            "python3 scripts/check_repo_harness.py",
            "--report-json",
            "--junit-out",
        ),
    ),
    FileRequirement(
        "scripts/llm_full_chain_regression.py",
        (
            "ai-shifu",
            "OPENAI_API_KEY",
            "Neo4jMemory",
            "llm-regression",
        ),
    ),
    FileRequirement(
        "scripts/evaluate_memory.py",
        (
            "--suite",
            "paper",
            "conclusion",
            "verified",
        ),
    ),
    FileRequirement(
        "scripts/public_benchmark_adapter.py",
        (
            "load_locomo_cases",
            "load_longmemeval_v2_cases",
            "evaluate_public_cases",
            "run_public_benchmark",
            "build_llm_reader",
            "Neo4jMemory",
        ),
    ),
    FileRequirement(
        "eval/memory_eval.json",
        (
            "paper_suite",
            "LongMemEval",
            "multi-concept convergence retrieval",
        ),
    ),
    FileRequirement(
        "tests/test_public_benchmark_adapter.py",
        (
            "PublicBenchmarkAdapterTests",
            "load_locomo_cases",
            "load_longmemeval_v2_cases",
            "has_synthetic_anchor_tokens",
        ),
    ),
    FileRequirement(
        "tests/fixtures/locomo_public_mini.json",
        (
            "sample_id",
            "conversation",
            "qa",
            "evidence",
        ),
    ),
    FileRequirement(
        "tests/fixtures/lme_v2_public_mini/questions.jsonl",
        (
            "question_id",
            "trajectory_ids",
            "evidence",
        ),
    ),
    FileRequirement(
        "tests/fixtures/lme_v2_public_mini/trajectories.jsonl",
        (
            "trajectory_id",
            "messages",
            "content",
        ),
    ),
    FileRequirement(
        "tests/test_neo4j_memory.py",
        (
            "Neo4jMemoryIntegrationTests",
            "LINKS_TO",
            "MentionIndex",
            "hit_count",
        ),
    ),
)


@dataclass
class HarnessReport:
    root: Path
    checked_files: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def add_checked(self, relative_path: str) -> None:
        if relative_path not in self.checked_files:
            self.checked_files.append(relative_path)

    def to_payload(self) -> dict[str, object]:
        return {
            "status": "failed" if self.errors else "passed",
            "root": str(self.root),
            "checked_files": sorted(self.checked_files),
            "standards": standard_catalog_payload(),
            "errors": self.errors,
            "warnings": self.warnings,
        }


def read_required_text(root: Path, relative_path: str, report: HarnessReport) -> str | None:
    path = root / relative_path
    if not path.exists():
        report.errors.append(f"Missing required file: {relative_path}")
        return None
    if not path.is_file():
        report.errors.append(f"Required path is not a file: {relative_path}")
        return None
    report.add_checked(relative_path)
    return path.read_text(encoding="utf-8")


def require_markers(root: Path, requirement: FileRequirement, report: HarnessReport) -> None:
    text = read_required_text(root, requirement.relative_path, report)
    if text is None:
        return
    for marker in requirement.markers:
        if marker not in text:
            report.errors.append(f"Missing marker '{marker}' in {requirement.relative_path}")


def check_required_files(root: Path, report: HarnessReport) -> None:
    for requirement in REQUIRED_FILES:
        require_markers(root, requirement, report)


def check_standard_docs(root: Path, report: HarnessReport) -> None:
    readme = root / "docs/standards/README.md"
    readme_text = readme.read_text(encoding="utf-8") if readme.exists() else ""
    for standard_id, standard in sorted(STANDARDS.items()):
        if standard_id not in readme_text:
            report.errors.append(f"Missing standard id '{standard_id}' in docs/standards/README.md")
        text = read_required_text(root, standard.owner_doc, report)
        if text is None:
            continue
        for heading in STANDARD_HEADINGS:
            if heading not in text:
                report.errors.append(f"Missing heading '{heading}' in {standard.owner_doc}")
        for marker in (standard.id, standard.enforcement):
            if marker not in text:
                report.errors.append(f"Missing standard marker '{marker}' in {standard.owner_doc}")


def check_concepts_taxonomy(root: Path, report: HarnessReport) -> None:
    text = read_required_text(root, "concepts.fixed.json", report)
    if text is None:
        return
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        report.errors.append(f"concepts.fixed.json is invalid JSON: {exc}")
        return
    if "generation" in payload:
        report.errors.append("concepts.fixed.json must not use generated Domain/Facet/Scope axes")
        return
    sources = payload.get("sources")
    if not isinstance(sources, dict) or not sources:
        report.errors.append("concepts.fixed.json must contain a non-empty sources object")
        return
    seeds = payload.get("seed_primitives")
    derivation = payload.get("derivation")
    if not isinstance(seeds, list) or not seeds:
        report.errors.append("concepts.fixed.json must contain non-empty seed_primitives")
        return
    if not isinstance(derivation, dict):
        report.errors.append("concepts.fixed.json must contain derivation metadata")
        return
    if not isinstance(derivation.get("operational_anchors"), list) or not derivation.get("operational_anchors"):
        report.errors.append("concepts.fixed.json derivation must contain operational_anchors")
        return
    if not isinstance(derivation.get("profiles"), dict) or not derivation.get("profiles"):
        report.errors.append("concepts.fixed.json derivation must contain profiles")
        return
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    try:
        from memory_neo4j import load_concepts  # noqa: PLC0415

        concepts = load_concepts(root / "concepts.fixed.json")
    except Exception as exc:
        report.errors.append(f"Failed to derive fixed concept catalog: {exc}")
        return

    if not 2000 <= len(concepts) <= 5000:
        report.errors.append(f"Sourced fixed concept catalog must contain 2000-5000 concepts, got {len(concepts)}")
    layer0_count = sum(1 for concept in concepts if concept.get("layer") == "layer0")
    layer1_count = sum(1 for concept in concepts if concept.get("layer") == "layer1")
    if not 80 <= layer0_count <= 200:
        report.errors.append(f"Layer 0 seed primitive ConceptNodes must contain 80-200 concepts, got {layer0_count}")
    if not 800 <= layer1_count <= 3000:
        report.errors.append(f"Layer 1 operational ConceptNodes must contain 800-3000 concepts, got {layer1_count}")

    seen_ids: set[str] = set()
    seed_ids = {str(seed.get("id", "")) for seed in seeds if isinstance(seed, dict)}
    required = {
        "id",
        "name",
        "description",
        "keywords",
        "aliases",
        "parent_id",
        "idf_weight",
        "tradition",
        "source_ref",
        "source_refs",
        "cognitive_role",
        "abstraction_level",
        "include_when",
        "exclude_when",
        "negative_examples",
        "seed_ids",
        "derivation_rule",
        "layer",
    }
    required_traditions = {
        "aristotle_categories",
        "kant_categories",
        "peirce_categories",
        "ranganathan_pmest",
        "bloom_anderson_krathwohl",
        "toulmin_argument",
        "wordnet_schema",
        "scientific_reasoning",
        "cognitive_memory",
    }
    prohibited_ids = {"concept_anchored_memory", "edge_concept_incidence", "neo4j_hyperedge_modeling", "family_support"}
    traditions: set[str] = set()
    cognitive_roles: set[str] = set()
    for index, concept in enumerate(concepts):
        if not isinstance(concept, dict):
            report.errors.append(f"Concept at index {index} must be an object")
            continue
        concept_id = str(concept.get("id", ""))
        if not concept_id:
            report.errors.append(f"Concept at index {index} is missing id")
        if concept_id in seen_ids:
            report.errors.append(f"Duplicate concept id: {concept_id}")
        seen_ids.add(concept_id)
        if concept_id in prohibited_ids:
            report.errors.append(f"Concept id is an implementation/entity label, not a generalized coordinate: {concept_id}")
        obsolete_fields = {"domain_id", "facet_id", "scope_id"} & set(concept)
        if obsolete_fields:
            report.errors.append(f"Concept {concept_id or index} contains obsolete generated-axis fields: {sorted(obsolete_fields)}")
        missing = sorted(required - set(concept))
        if missing:
            report.errors.append(f"Concept {concept_id or index} missing fields: {missing}")
        source_ref = concept.get("source_ref")
        if source_ref not in sources:
            report.errors.append(f"Concept {concept_id or index} source_ref is not declared in sources: {source_ref}")
        source_refs = concept.get("source_refs")
        if not isinstance(source_refs, list) or not source_refs or set(source_refs) - set(sources):
            report.errors.append(f"Concept {concept_id or index} source_refs must be a non-empty subset of sources")
        concept_seed_ids = concept.get("seed_ids")
        if not isinstance(concept_seed_ids, list) or not concept_seed_ids or set(concept_seed_ids) - seed_ids:
            report.errors.append(f"Concept {concept_id or index} seed_ids must be a non-empty subset of seed_primitives")
        for field_name in ("include_when", "exclude_when"):
            if not isinstance(concept.get(field_name), str) or not concept.get(field_name).strip():
                report.errors.append(f"Concept {concept_id or index} {field_name} must be non-empty")
        if not isinstance(concept.get("negative_examples"), list) or not concept.get("negative_examples"):
            report.errors.append(f"Concept {concept_id or index} negative_examples must be non-empty")
        if concept.get("tradition"):
            traditions.add(str(concept["tradition"]))
        if concept.get("cognitive_role"):
            cognitive_roles.add(str(concept["cognitive_role"]))
        if not isinstance(concept.get("keywords"), list) or not concept.get("keywords"):
            report.errors.append(f"Concept {concept_id or index} must have non-empty keywords")
        if not isinstance(concept.get("aliases"), list):
            report.errors.append(f"Concept {concept_id or index} aliases must be a list")
        idf_weight = concept.get("idf_weight")
        if not isinstance(idf_weight, int | float) or idf_weight <= 0:
            report.errors.append(f"Concept {concept_id or index} idf_weight must be positive")

    missing_traditions = sorted(required_traditions - traditions)
    if missing_traditions:
        report.errors.append(f"concepts.fixed.json missing required thinking traditions: {missing_traditions}")
    if len(cognitive_roles) < 10:
        report.errors.append(f"concepts.fixed.json must expose at least 10 cognitive roles, got {len(cognitive_roles)}")

    parent_ids = {concept.get("parent_id") for concept in concepts if concept.get("parent_id")}
    missing_parents = sorted(parent_ids - seen_ids)
    for parent_id in missing_parents:
        report.errors.append(f"Concept parent_id does not exist: {parent_id}")


def check_python_surfaces(root: Path, report: HarnessReport) -> None:
    text = read_required_text(root, "memory_neo4j.py", report)
    if text is None:
        return
    for marker in ("Neo4jMemory", "ingest_memory", "retrieve_memory", "load_concepts", "MentionIndex"):
        if marker not in text:
            report.errors.append(f"Missing memory implementation marker '{marker}' in memory_neo4j.py")


def check_public_benchmark_surface(root: Path, report: HarnessReport) -> None:
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    try:
        from scripts.evaluate_memory import generate_paper_retrieval_cases  # noqa: PLC0415
        from scripts.public_benchmark_adapter import (  # noqa: PLC0415
            has_synthetic_anchor_tokens,
            load_locomo_cases,
            load_longmemeval_v2_cases,
            load_qmsum_cases,
        )
    except Exception as exc:
        report.errors.append(f"Failed to import public benchmark surface: {exc}")
        return

    locomo_cases = load_locomo_cases(root / "tests/fixtures/locomo_public_mini.json")
    lme_v2_cases = load_longmemeval_v2_cases(root / "tests/fixtures/lme_v2_public_mini", tier="small")
    qmsum_cases = load_qmsum_cases(root / "tests/fixtures/qmsum_public_mini.json")
    if not locomo_cases:
        report.errors.append("LoCoMo public fixture did not produce cases")
    if not lme_v2_cases:
        report.errors.append("LongMemEval-V2 public fixture did not produce cases")
    if not qmsum_cases:
        report.errors.append("QMSum public fixture did not produce cases")
    for case in [*locomo_cases, *lme_v2_cases, *qmsum_cases]:
        if has_synthetic_anchor_tokens(case["query"]):
            report.errors.append(f"Public benchmark query contains synthetic anchor tokens: {case['case_id']}")
        if not case.get("episodes"):
            report.errors.append(f"Public benchmark case has no ingest episodes: {case['case_id']}")
        if case.get("ability") != "general_query" and not case.get("evidence_sources"):
            report.errors.append(f"Public benchmark case has no evidence sources: {case['case_id']}")

    for case in generate_paper_retrieval_cases(25):
        if has_synthetic_anchor_tokens(case["query"]):
            report.errors.append(f"Paper retrieval query contains synthetic anchor tokens: {case['id']}")
        if not str(case["query"]).endswith(("?", "？")):
            report.errors.append(f"Paper retrieval query must be natural-language question text: {case['id']}")


def validate_repo(root: Path | str = ROOT) -> HarnessReport:
    repo_root = Path(root).resolve()
    report = HarnessReport(root=repo_root)
    check_required_files(repo_root, report)
    check_standard_docs(repo_root, report)
    check_concepts_taxonomy(repo_root, report)
    check_python_surfaces(repo_root, report)
    check_public_benchmark_surface(repo_root, report)
    return report


def write_json_report(path: Path, report: HarnessReport) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report.to_payload(), indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_junit_report(path: Path, report: HarnessReport) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    failures = len(report.errors)
    lines = [
        f'<testsuite name="repo-harness" tests="1" failures="{failures}">',
        '  <testcase classname="repo" name="check_repo_harness">',
    ]
    if report.errors:
        message = escape("; ".join(report.errors))
        body = escape("\n".join(report.errors))
        lines.append(f'    <failure message="{message}">{body}</failure>')
    lines.extend(["  </testcase>", "</testsuite>"])
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(ROOT), help="Repository root to validate.")
    parser.add_argument("--report-json", help="Optional path for stable JSON output.")
    parser.add_argument("--junit-out", help="Optional path for JUnit XML output.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    report = validate_repo(Path(args.root))

    if args.report_json:
        write_json_report(Path(args.report_json), report)
    if args.junit_out:
        write_junit_report(Path(args.junit_out), report)

    if report.errors:
        print("Repository harness validation failed:", file=sys.stderr)
        for error in report.errors:
            print(f" - {error}", file=sys.stderr)
        return 1

    print("Repository harness validation passed.")
    if report.warnings:
        print("Warnings:")
        for warning in report.warnings:
            print(f" - {warning}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
