# Research Report: Source-Grounded Fixed-Anchor Memory Prototype

## Research Question

Can an agent long-term memory system use a fixed, finite, source-grounded
concept catalog as semantic anchors, store user/agent experience as dynamic
episodic memory hyperedges, and improve structural retrieval through
multi-anchor convergence plus provenance, recency, importance, and mention
matches?

This is not a claim about Neo4j as a contribution. Neo4j is the implementation
backend used to make the representation testable.

## Benchmark Comparison

| Benchmark | What it measures | Shared with this prototype | Direct numeric comparison? | Why |
| --- | --- | --- | --- | --- |
| MemGPT | External long-term memory and virtual context management under limited context. | Supports the premise that long-term agent memory is a real system problem. | No | MemGPT is a memory-management architecture, not this fixed-anchor retrieval benchmark. |
| GraphRAG | Graph-structured retrieval for connect-the-dots synthesis across fragments. | Supports graph organization as a retrieval mechanism. | No | This prototype does not run GraphRAG communities or claim GraphRAG superiority. |
| LongMemEval / LongMemEval-V2 | Long-term interactive memory and agent experience memory over curated questions. | Motivates information extraction, multi-session, temporal, update, abstention, workflow, and gotcha cases. | No | This prototype now has a schema adapter, fixture evidence scoring, and fixture LLM-reader scoring, but not reader-stage QA accuracy on full public splits. |
| LoCoMo | Long multi-session conversational memory with QA, event summarization, and multimodal dialogue generation. | Motivates multi-session and temporal memory cases. | No | This prototype now has a schema adapter, fixture evidence scoring, and fixture LLM-reader scoring, but not full-data LoCoMo F1 answer scoring or multimodal tasks. |
| LongBench / RULER | Long-context and synthetic stress evaluation. | Motivates standardized, configurable retrieval stress. | No | This prototype does not yet sweep token length or evaluate generated answers. |

Conclusion: current scores are internal structural-memory evidence only.
They are not public benchmark results.

## Current Prototype

| Component | Current state |
| --- | --- |
| Fixed catalog | 2380 runtime `ConceptNode` records. |
| Layer 0 | 80 source-grounded cognitive and knowledge-organization primitives. |
| Layer 1 | 2300 operational retrieval coordinates. |
| Dynamic memory | Runtime ingestion creates `MemoryEdge`, `LINKS_TO`, and `MentionIndex`, not new `ConceptNode`. |
| Retrieval scoring | Concept match, multi-anchor convergence, edge similarity, mention match, importance, recency, and superseded penalty. |
| Evaluation | Smoke and paper suites report catalog, concept matching, mention boundary, dynamic edge boundary, convergence retrieval, baselines, ablations, and failure cases. |
| Public adapters | LoCoMo and LongMemEval-V2 fixture adapters ingest public-schema episodes into Neo4j and report evidence recall, hit rate, MRR, ability breakdowns, LLM-reader answer accuracy, and failure cases. |

## Better Than

The prototype may claim only these internal structural advantages:

- Better than unbounded entity-as-concept growth on the boundary check:
  ingestion leaves `ConceptNode` count unchanged while dynamic memory edges grow.
- Better than a tiny architecture-label list: the catalog now separates sourced
  Layer 0 primitives from operational Layer 1 retrieval coordinates.
- Better than an untested demo: evaluation now includes baseline, ablation, and
  public-schema fixture reporting with failure cases.

## Worse Than

The prototype remains weaker than public benchmark setups:

- Worse than LongMemEval/LongMemEval-V2 as evidence: only fixture retrieval and
  fixture LLM-reader scoring are wired; there is no full public split run or
  official scoring.
- Worse than LoCoMo as dialogue realism: only fixture retrieval and fixture
  LLM-reader scoring are wired; there is no full 300-turn dialogue run,
  event-summary scoring, or multimodal generation task.
- Worse than mature retrieval systems as implementation: embeddings are sparse
  deterministic prototype vectors, not production embeddings or LLM rerankers.
- Worse than GraphRAG as graph retrieval coverage: no community detection,
  summarization hierarchy, or GraphRAG-style adapter yet.

## Not Claimed

The current result does not claim:

- SOTA on LongMemEval, LoCoMo, LongBench, RULER, or any public leaderboard.
- Superiority over Mem0, Graphiti, GraphRAG, vector databases, or commercial
  assistants.
- That synthetic internal scores transfer to human-authored long-term memory
  QA.

## Required Baselines

The internal paper suite reports:

- vector-only retrieval
- keyword/BM25-lite retrieval
- entity-as-node graph retrieval
- fixed-concept retrieval without convergence
- full convergence model

These are necessary but not sufficient for a paper claim.

## Required Ablations

The internal paper suite reports:

- no `MentionIndex`
- no recency
- no convergence bonus
- primitive-only catalog
- operational-only catalog
- hybrid layered catalog

Failure cases are part of the report, not an afterthought.

## Next Research Step

The next publishable step is to run the adapters at full scale and add reader
scoring:

1. LongMemEval-V2 adapter: ingest agent/environment histories as `MemoryEdge`
   episodes from the official local data root, retrieve top edges for each
   question, use a fixed reader model, and score with the official labels where
   available.
2. LoCoMo adapter: ingest multi-session dialogue turns and evaluate QA plus
   event summarization with official labels.
3. GraphRAG-style baseline: build entity/community retrieval over the same
   ingested material and compare against the fixed-anchor model.

Only after those adapters, baselines, ablations, and failure analyses can the
project approach a paper-level claim.

## Verification

Run:

```bash
docker compose up -d
.venv/bin/python scripts/evaluate_memory.py --suite paper > /tmp/edege-memory-paper-eval.json
.venv/bin/python scripts/public_benchmark_adapter.py \
  --benchmark locomo \
  --data-path tests/fixtures/locomo_public_mini.json \
  --output-json /tmp/edege-locomo-public-fixture.json
.venv/bin/python scripts/public_benchmark_adapter.py \
  --benchmark lme-v2 \
  --data-root tests/fixtures/lme_v2_public_mini \
  --tier small \
  --output-json /tmp/edege-lme-v2-public-fixture.json
python3 - <<'PY'
import json
p = json.load(open('/tmp/edege-memory-paper-eval.json'))
print(p['status'], p['research_context']['overall_judgement'])
for step in p['steps']:
    print(step['step'], step['verified'])
    print(step['details'].get('metrics', step['details'].get('layer_counts', {})))
print(p['steps'][-1]['details']['failure_cases_reported'])
PY
```
