# STD-MEMORY-001: Fixed Concept Taxonomy

## Intent

The repository protects the core model: fixed finite layered source-grounded
semantic coordinates plus dynamic memory hyperedges.

## Scope

- `concepts.fixed.json`
- `docs/evaluation.md`
- `eval/memory_eval.json`
- `scripts/evaluate_memory.py`
- `memory_neo4j.py`
- ingest and retrieve behavior around `ConceptNode`, `MemoryEdge`,
  `EdgeConceptLink`, and `MentionIndex`

## Automatic Enforcement

`python3 scripts/check_repo_harness.py`

## Evidence

Layered catalog validation, paper benchmark output, standard catalog output,
and the Neo4j demo showing multiple fixed concepts converging on the same
memory edge.

## Repair Path

If a concrete person, project, file, or technology name is added as a
`ConceptNode`, move it to mention extraction. If an implementation mechanism
such as `LINKS_TO` or Neo4j storage mechanics is added as a fixed node, move it
to schema/docs/code instead. Keep `id`, `name`, `description`, `keywords`,
`aliases`, `parent_id`, `idf_weight`, `tradition`, `source_ref`,
`cognitive_role`, `abstraction_level`, `include_when`, `exclude_when`, and
`negative_examples` valid for every fixed concept.

## Revision Trigger

Update this standard when the memory model intentionally changes away from
fixed concept nodes or when the taxonomy format changes.
