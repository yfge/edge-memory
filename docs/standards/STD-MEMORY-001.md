# STD-MEMORY-001: Fixed Concept Taxonomy

## Intent

The repository protects the core model: fixed finite architecture concepts plus
dynamic memory hyperedges.

## Scope

- `concepts.fixed.json`
- `memory_neo4j.py`
- ingest and retrieve behavior around `ConceptNode`, `MemoryEdge`,
  `EdgeConceptLink`, and `MentionIndex`

## Automatic Enforcement

`python3 scripts/check_repo_harness.py`

## Evidence

Taxonomy validation, standard catalog output, and the Neo4j demo showing
multiple fixed concepts converging on the same memory edge.

## Repair Path

If a concrete person, project, file, or technology name is added as a
`ConceptNode`, move it to mention extraction unless it is an architecture
concept. Keep `id`, `name`, `description`, `keywords`, `aliases`, `parent_id`,
and `idf_weight` valid for every fixed concept.

## Revision Trigger

Update this standard when the memory model intentionally changes away from
fixed concept nodes or when the taxonomy format changes.
