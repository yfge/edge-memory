# Memory Evaluation And Fixed Node Derivation

## Research Hypothesis

Agent long-term memory should not rely only on an infinitely growing entity
knowledge graph. The prototype tests a different primary structure:

```text
fixed source-grounded semantic coordinates
+ dynamic episodic MemoryEdge records
+ MentionIndex for concrete entities
+ multi-anchor convergence retrieval
```

Neo4j is an implementation backend. The research claim is about representation,
retrieval, and evaluation.

## Benchmark Basis

The evaluation design follows these external anchors:

- MemGPT: finite context creates a real need for external long-term memory and
  virtual context management.
  Source: https://arxiv.org/pdf/2310.08560
- Microsoft GraphRAG: graph structure is useful when retrieval must connect
  information across fragments.
  Source: https://microsoft.github.io/graphrag/
- LongMemEval / LongMemEval-V2: long-term memory evaluation should cover
  information extraction, multi-session reasoning, temporal reasoning,
  knowledge updates, abstention, and agent experience memory.
  Sources: https://arxiv.org/abs/2410.10813 and
  https://arxiv.org/html/2605.12493v1
- LoCoMo: long-term conversational memory should include long-range dialogue,
  temporal/event consistency, and human-verified grounding.
  Source: https://snap-research.github.io/locomo/
- LongBench and RULER: long-context evaluation should include standardized,
  multitask, configurable retrieval stress, not only happy-path lookup.
  Sources: https://aclanthology.org/2024.acl-long.172/ and
  https://arxiv.org/abs/2404.06654
- Knowledge Organization Systems: a fixed organization layer can bridge user
  information needs and indexed material.
  Source: https://www.clir.org/pubs/reports/pub91/1knowledge/

Conclusion: the benchmark must include catalog provenance, entity boundaries,
temporal updates, multi-anchor retrieval, baselines, ablations, public-schema
adapters, and failure cases. It must not claim public benchmark superiority
until full-data runs, reader-stage answer scoring, and stronger baselines are
reported.

## Fixed Node Derivation

The fixed `ConceptNode` catalog is layered.

Layer 0 contains 80 source-grounded cognitive and knowledge-organization
primitives. Sources include Aristotle categories, Kant categories, Peirce
semiotics, Ranganathan PMEST, Bloom/Anderson-Krathwohl, Toulmin argument,
WordNet/Schema.org, scientific reasoning, and cognitive memory.

Layer 1 contains 2300 operational retrieval coordinates. These are not runtime
entities. They are fixed anchors for agent memory, retrieval, evaluation,
software-agent work, governance, and research representation. Layer 1 is
derived from explicit operational anchor families and compatible source-backed
cognitive lenses, not from the old unreviewed `Domain x Facet x Scope` matrix.

Every concept carries:

- `tradition`
- `source_ref` and `source_refs`
- `cognitive_role`
- `abstraction_level`
- `include_when`
- `exclude_when`
- `aliases`
- `negative_examples`
- `seed_ids`
- `derivation_rule`
- `layer`

Conclusion: fixed does not mean tiny, and sourced does not mean only
philosophical. Layer 0 gives theoretical provenance; Layer 1 gives retrieval
precision.

Validation:

- `tests/test_concept_taxonomy.py` checks 80-200 Layer 0 nodes, 800-3000 Layer 1
  nodes, 2000-5000 total nodes, source coverage, provenance fields, and no old
  generated-axis fields.
- `scripts/check_repo_harness.py` validates the derived catalog shape.
- `tests/test_neo4j_memory.py` verifies Neo4j is seeded with the fixed catalog.

## Entity Boundary

Entities are not removed. They are kept out of the fixed semantic coordinate
catalog.

Concrete people, project names, files, services, technologies, accounts, and
vendors are indexed as `MentionIndex` records connected to dynamic
`MemoryEdge` records. They are not added as `ConceptNode`.

Conclusion: entity graph information is useful, but it must not become the
unbounded primary concept catalog.

Validation:

- `mention_boundary` checks mention extraction and prohibited entity leakage.
- `dynamic_edge_boundary` checks runtime writes grow `MemoryEdge`, not
  `ConceptNode`.
- `retrieve_memory` includes mention-match scoring after candidate edges are
  found through fixed concepts.

## Baselines And Ablations

The paper suite reports internal comparisons for:

- vector-only retrieval
- keyword/BM25-lite retrieval
- entity-as-node graph retrieval
- fixed-concept retrieval without convergence bonus
- full model: fixed concepts + dynamic edges + convergence + MentionIndex

It also reports ablations:

- no `MentionIndex`
- no recency
- no convergence bonus
- primitive-only catalog
- operational-only catalog
- hybrid layered catalog

Conclusion: current results are internal structural evidence only. Public
claims require real adapters and stronger baselines.

## Public Benchmark Adapters

`scripts/public_benchmark_adapter.py` provides schema adapters for:

- LoCoMo-style files: `sample.conversation[].dialogue[]` plus `sample.qa[]`.
- LongMemEval-V2-style files: `questions.jsonl`, `trajectories.jsonl`, and
  `haystacks/lme_v2_<tier>.json`.
- QMSum-style files: `meeting_transcripts[]`, `general_query_list[]`, and
  `specific_query_list[].relevant_text_span`.

The adapter normalizes each public question into:

- natural-language `query`
- `episodes` to ingest as dynamic `MemoryEdge` records
- `evidence_sources` used for retrieval evidence scoring
- `ability` / category labels for breakdowns
- `expected_answer` for future reader-stage evaluation

The default adapter scores retrieval evidence. With `--llm-reader`, it also
uses a fixed OpenAI-compatible reader and judge to report
`reader_answer_accuracy`, `reader_exact_or_contained`, reader failure cases, and
the LLM model used. These reader metrics are fixture-level checks, not official
full public split scores.

Validation fixtures:

```bash
python3 scripts/public_benchmark_adapter.py \
  --benchmark locomo \
  --data-path tests/fixtures/locomo_public_mini.json

python3 scripts/public_benchmark_adapter.py \
  --benchmark locomo \
  --data-path tests/fixtures/locomo_public_mini.json \
  --llm-reader

python3 scripts/public_benchmark_adapter.py \
  --benchmark lme-v2 \
  --data-root tests/fixtures/lme_v2_public_mini \
  --tier small

python3 scripts/public_benchmark_adapter.py \
  --benchmark qmsum \
  --data-path tests/fixtures/qmsum_public_mini.json
```

Conclusion: public-schema ingestion and fixture-level LLM reader scoring are
now executable. This is still not a public leaderboard claim because the
repository fixture is intentionally tiny and full official split scoring is not
run here.

## Validation Steps

| Step | Conclusion | Verification |
| --- | --- | --- |
| Fixed catalog | `ConceptNode` is finite, layered, source-grounded, and fixed at runtime. | `fixed_catalog` checks size, layer counts, source refs, and prohibited IDs. |
| Concept matching | Episodes map into sourced semantic coordinates. | `concept_matching` reports recall@1, recall@5, recall@10, MRR, and metadata coverage. |
| Entity boundary | Concrete entities stay in `MentionIndex`. | `mention_boundary` checks mentions and fixed catalog leakage. |
| Dynamic memories | Writes grow `MemoryEdge`, not `ConceptNode`. | `dynamic_edge_boundary` compares node and edge counts before/after ingest. |
| Convergence retrieval | Multiple fixed concepts can converge on the same dynamic edge. | `neo4j_convergence_retrieval` reports top-1 accuracy and convergence rate. |
| Baselines and ablations | Baselines and failure cases are reported before research claims. | `baseline_and_ablation_report` reports per-model top-1 and failed cases. |
| Public adapters | Real benchmark schemas can be normalized into natural-language queries, episodes, evidence sources, and metrics. | `tests/test_public_benchmark_adapter.py` and `scripts/public_benchmark_adapter.py` fixture runs report evidence recall, MRR, ability breakdowns, and failures. |

Run:

```bash
python3 scripts/evaluate_memory.py --suite smoke
python3 scripts/evaluate_memory.py --suite paper
```
