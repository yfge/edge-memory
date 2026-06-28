# edge-memory

English | [中文](README.zh-CN.md)

`edge-memory` is a research prototype for agent long-term memory. Neo4j is the
storage backend, not the contribution. The hypothesis is:

> A long-term agent memory system can use a fixed, finite, source-grounded
> concept catalog as semantic anchors, while storing user/agent experience as
> dynamically growing episodic hyperedges. Retrieval ranks memory edges by
> multi-anchor convergence, provenance, recency, importance, and mention
> matches.

The design does not reject entity graphs. It rejects making entity nodes the
main unbounded memory structure. People, projects, files, tools, and vendors
stay in `MentionIndex` / entity mentions; fixed `ConceptNode` records remain
semantic coordinates.

Positioning: Edge Memory explores whether a fixed, source-grounded semantic
catalog can improve interpretability and reranking for agent long-term memory,
while dynamic entity/event/time indexes handle primary recall.

## Architecture

```mermaid
flowchart TD
    Q["User Query"] --> R1["BM25 / Token Recall"]
    Q --> R2["EntityMention Recall"]
    Q --> R3["TimeIndex Recall"]
    Q --> R4["EventIndex Recall"]
    R1 --> C["Candidate MemoryEdges"]
    R2 --> C
    R3 --> C
    R4 --> C
    C --> A["Fixed Concept Anchors"]
    A --> S["Convergence Rerank + Explanation"]
    S --> E["Evidence Pack"]
    E --> L["LLM Reader / Answer"]
```

## Project Idea

The prototype tests a narrow representation idea:

- `ConceptNode` stays fixed, finite, and source-grounded: the repository derives
  2380 runtime nodes from a layered catalog, with 80 Layer 0 cognitive/knowledge
  primitives and 2300 Layer 1 operational retrieval coordinates.
- Every concept carries provenance and catalog rules: `tradition`, `source_ref`,
  `source_refs`, `cognitive_role`, `abstraction_level`, `include_when`,
  `exclude_when`, `aliases`, and `negative_examples`.
- `MemoryEdge` grows dynamically and stores `raw_text`, `summary`, `source`,
  timestamps, confidence, importance, embeddings, and supersession metadata.
- `LINKS_TO` relationships model `EdgeConceptLink` with `weight` and `role`.
- `MentionIndex` stores concrete entities, files, tools, and project names so
  fixed concept nodes do not grow without bound.
- Retrieval maps a query to top concepts, finds related memory edges in Neo4j,
  boosts edges hit by multiple concepts, adds mention-match scoring, and returns
  raw evidence.

The latest full public benchmark result changed the conclusion: fixed semantic
anchors are useful as an interpretation/reranking layer, but they are too
abstract to be the only recall mechanism for real long-term memory QA.

## Evaluation Results

Internal synthetic suites still pass, but public LoCoMo and QMSum runs are the
important ones.

| Evaluation | Cases | recall@1 | recall@5 | MRR | Result |
| --- | ---: | ---: | ---: | ---: | --- |
| Internal paper retrieval | 60 | - | - | - | top1 `0.9333`, convergence `1.0` |
| LoCoMo full, fixed-concept convergence | 1986 | `0.0242` | `0.0767` | `0.0414` | fails public recall |
| LoCoMo full, token-overlap baseline | 1986 | `0.2230` | `0.3900` | `0.2835` | much stronger |
| LoCoMo full, Jaccard baseline | 1986 | `0.0979` | `0.2195` | `0.1409` | stronger |
| QMSum test, fixed-concept convergence | 281 | `0.1475` | `0.4385` | `0.2566` | below lexical baseline |
| QMSum test, token-overlap baseline | 281 | `0.3238` | `0.5574` | `0.4031` | stronger |
| LoCoMo fixture + LLM reader | 2 | `1.0` | `1.0` | `1.0` | answer accuracy `1.0` |
| LongMemEval-V2 fixture + LLM reader | 2 | `0.5` | `0.5` | `0.5` | answer accuracy `0.5` |

Full LoCoMo run details:

- Source: official `snap-research/locomo` `data/locomo10.json`.
- Loaded 10 conversations, 1986 QA cases, 1982 labelled with evidence.
- Ingested 5882 episodes into Neo4j.
- Cached 10580 memory edges/links for ranking after ingest.

Conclusion: the current pure fixed-concept convergence retriever is a No-Go as
the primary recall method. It loses badly to a simple lexical baseline.

QMSum test run details:

- Source: official `Yale-LILY/QMSum` `data/ALL/test`.
- Loaded 35 meetings, 281 query cases, 244 labelled with `relevant_text_span`.
- Ingested 20701 transcript turns into Neo4j; cached 21719 memory edges after
  episode splitting.
- Wall time on this machine: `14:20.68`.

## Quick Start

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
docker compose up -d
.venv/bin/python memory_neo4j.py
```

## Tests

The main regression target is real Neo4j behavior:

```bash
docker compose up -d
.venv/bin/python -m unittest discover -s tests -p 'test_*.py' -v
```

The benchmark has two suites. Smoke is for fast validation; paper is a larger
research-style suite with catalog, concept matching, mention-boundary, dynamic
edge, convergence-retrieval, baseline, ablation, and failure-case metrics:

```bash
.venv/bin/python scripts/evaluate_memory.py --suite smoke
.venv/bin/python scripts/evaluate_memory.py --suite paper
```

The current research report is explicit about comparability: these metrics are
internal structural-memory results, not public LongMemEval/LoCoMo leaderboard
claims. See `docs/research_report.md`.

Public benchmark adapters are wired for real schema ingestion. The repository
keeps only tiny fixtures; point the same commands at downloaded official data
for larger runs:

```bash
.venv/bin/python scripts/public_benchmark_adapter.py \
  --benchmark locomo \
  --data-path tests/fixtures/locomo_public_mini.json \
  --output-json /tmp/edge-locomo-public-fixture.json

.venv/bin/python scripts/public_benchmark_adapter.py \
  --benchmark lme-v2 \
  --data-root tests/fixtures/lme_v2_public_mini \
  --tier small \
  --output-json /tmp/edge-lme-v2-public-fixture.json

.venv/bin/python scripts/public_benchmark_adapter.py \
  --benchmark qmsum \
  --data-path tests/fixtures/qmsum_public_mini.json \
  --output-json /tmp/edge-qmsum-public-fixture.json
```

These commands ingest fixture episodes into Neo4j and report evidence
recall@1, evidence recall@5, hit rate@5, MRR, ability breakdowns, and failure
cases. Add `--llm-reader` to generate answers from retrieved memories and score
them with an LLM judge:

```bash
.venv/bin/python scripts/public_benchmark_adapter.py \
  --benchmark locomo \
  --data-path tests/fixtures/locomo_public_mini.json \
  --llm-reader
```

The LLM reader evaluates fixture answer correctness only. It is not an
official full-split public leaderboard score.

For a full LLM + Neo4j regression, the script can load OpenAI-compatible
credentials from a neighboring `ai-shifu` checkout without printing or writing
secrets:

```bash
.venv/bin/python scripts/llm_full_chain_regression.py
```

## Harness

- Agent entrypoint: `AGENTS.md`
- Evaluation design: `docs/evaluation.md`
- Research report: `docs/research_report.md`
- Validation matrix: `docs/validation.md`
- Standard catalog: `docs/standards/README.md`
- Local harness check: `python3 scripts/check_repo_harness.py`

## Evolution Direction

Do not make people, projects, files, and events part of the fixed
`ConceptNode` catalog. The fixed catalog should stay small enough to be stable
and interpretable. The next version should add stronger dynamic recall indexes:

- `EntityMention` / `MentionIndex` for people, objects, places, projects, files,
  and tools.
- `EventIndex` for subject-predicate-object facts such as "Caroline went to
  the LGBTQ support group".
- `TimeIndex` for session dates, absolute dates, relative time phrases, and
  dialogue ids.
- A hybrid ranker: token/BM25/entity/time candidate recall first; fixed
  concepts only rerank and explain.

Next Go/No-Go gate: rerun full LoCoMo and beat token overlap recall@5 `0.39`.
If it cannot beat that baseline, keep this as an architecture experiment rather
than a paper-track retrieval method.
