# edge-memory

[English](README.md) | 中文

`edge-memory` 是一个 Agent 长期记忆研究原型。Neo4j 是存储后端，不是贡献本身。项目假设是：

> 长期 Agent 记忆可以使用固定、有限、有来源的概念目录作为语义锚点，
> 把用户/Agent 的真实经验存为动态增长的情景记忆超边；检索时按多锚点
> 汇合、来源、时效、重要性和实体提及匹配来排序记忆边。

这个设计不是否定实体图谱。它否定的是把实体节点作为主记忆结构无限膨胀。
人名、项目名、文件名、工具名和公司名仍然重要，但它们进入 `MentionIndex` /
实体提及索引，而不是进入固定 `ConceptNode`。

定位：Edge Memory 不是用固定概念图替代记忆检索，而是测试固定语义目录能否作为
长期记忆的解释层和重排层；主召回应交给动态实体、事件、时间和词面索引。

## 架构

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

## 项目思路

这个原型测试一个很窄的表示假设：

- `ConceptNode` 固定、有限、有来源；仓库从双层目录派生 2380 个运行时节点：
  80 个 Layer 0 认知/知识组织原语，2300 个 Layer 1 操作性检索坐标。
- 每个概念节点带 provenance 和目录规则：`tradition`、`source_ref`、
  `source_refs`、`cognitive_role`、`abstraction_level`、`include_when`、
  `exclude_when`、`aliases`、`negative_examples`。
- `MemoryEdge` 动态增长，保存 `raw_text`、`summary`、`source`、时间、置信度、重要性、embedding 和覆盖关系。
- `LINKS_TO` 关系模拟 `EdgeConceptLink`，保存 `weight` 和 `role`。
- `MentionIndex` 保存具体实体、文件、工具和项目名，避免固定概念节点无限膨胀。
- 检索先把 query 映射到 top concepts，再从 Neo4j 反查相关 memory edges；
  多个概念命中同一条边时提高得分，同时加入实体提及匹配，并返回原始证据。

最新完整公开评测改变了结论：固定语义锚点适合做解释层和重排层，但太抽象，
不能单独承担真实长期记忆 QA 的主召回。

## 评测结果

内部 synthetic suite 仍然通过，但真正重要的是公开 LoCoMo 和 QMSum 结果。

| 评测 | cases | recall@1 | recall@5 | MRR | 结论 |
| --- | ---: | ---: | ---: | ---: | --- |
| 内部 paper retrieval | 60 | - | - | - | top1 `0.9333`，convergence `1.0` |
| 完整 LoCoMo，固定概念汇合 | 1986 | `0.0242` | `0.0767` | `0.0414` | 公开召回失败 |
| 完整 LoCoMo，token overlap baseline | 1986 | `0.2230` | `0.3900` | `0.2835` | 明显更强 |
| 完整 LoCoMo，Jaccard baseline | 1986 | `0.0979` | `0.2195` | `0.1409` | 更强 |
| QMSum test，固定概念汇合 | 281 | `0.1475` | `0.4385` | `0.2566` | 低于词面 baseline |
| QMSum test，token overlap baseline | 281 | `0.3238` | `0.5574` | `0.4031` | 更强 |
| LoCoMo fixture + LLM reader | 2 | `1.0` | `1.0` | `1.0` | answer accuracy `1.0` |
| LongMemEval-V2 fixture + LLM reader | 2 | `0.5` | `0.5` | `0.5` | answer accuracy `0.5` |

完整 LoCoMo 运行细节：

- 数据源：官方 `snap-research/locomo` 的 `data/locomo10.json`。
- 载入 10 个 conversation，1986 个 QA case，其中 1982 个带 evidence。
- 写入 Neo4j 5882 个 episode。
- 写入后缓存 10580 条 memory edge/link 参与 ranking。

结论：当前“纯固定概念汇合检索”不能作为主召回方法，已经明确输给简单词面 baseline。

QMSum test 运行细节：

- 数据源：官方 `Yale-LILY/QMSum` 的 `data/ALL/test`。
- 载入 35 个 meeting，281 个 query case，其中 244 个带 `relevant_text_span`。
- 写入 Neo4j 20701 个 transcript turn；episode splitting 后缓存 21719 条 memory edge。
- 本机耗时：`14:20.68`。

## 快速开始

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
docker compose up -d
.venv/bin/python memory_neo4j.py
```

## 测试

主要回归目标是真实 Neo4j 链路：

```bash
docker compose up -d
.venv/bin/python -m unittest discover -s tests -p 'test_*.py' -v
```

评测分两层：smoke 用于快速验证；paper 是更大的研究级评测，包含
catalog、概念匹配、实体边界、动态边、汇合检索、baseline、ablation 和失败案例指标：

```bash
.venv/bin/python scripts/evaluate_memory.py --suite smoke
.venv/bin/python scripts/evaluate_memory.py --suite paper
```

当前研究报告会明确可比性边界：这些指标是内部结构化记忆结果，不是
LongMemEval/LoCoMo 公开榜单结论。见 `docs/research_report.md`。

公开 benchmark adapter 已经接入真实 schema。仓库只保留小型 fixture；更大规模运行时把同一命令指向本地下载的官方数据：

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

这些命令会把 fixture episodes 写入 Neo4j，并输出 evidence recall@1、
evidence recall@5、hit rate@5、MRR、能力分组和失败案例。加上 `--llm-reader`
后，会用检索到的记忆生成答案，并用 LLM judge 评估语义正确性：

```bash
.venv/bin/python scripts/public_benchmark_adapter.py \
  --benchmark locomo \
  --data-path tests/fixtures/locomo_public_mini.json \
  --llm-reader
```

LLM reader 目前只评估 fixture 答案正确性，不是官方完整公开榜单分数。

全链路 LLM + Neo4j 回归可以从相邻 `ai-shifu` 仓库读取 OpenAI-compatible 凭据；脚本不会打印或写入密钥：

```bash
.venv/bin/python scripts/llm_full_chain_regression.py
```

## Harness

- Agent 入口：`AGENTS.md`
- 评测设计：`docs/evaluation.md`
- 研究报告：`docs/research_report.md`
- 验证矩阵：`docs/validation.md`
- 标准目录：`docs/standards/README.md`
- 本地 harness 检查：`python3 scripts/check_repo_harness.py`

## 演进方向

不要把人名、项目名、文件名和具体事件塞进固定 `ConceptNode`。固定目录应该保持稳定、
有限、可解释。下一版应该补强动态召回索引：

- `EntityMention` / `MentionIndex`：人、物、地点、项目、文件、工具。
- `EventIndex`：subject-predicate-object 事实，例如 “Caroline went to the LGBTQ support group”。
- `TimeIndex`：session date、绝对日期、相对时间短语、dialogue id。
- hybrid ranker：先用 token/BM25/entity/time 做 candidate recall，再用固定概念做 rerank 和解释。

下一轮 Go/No-Go：重跑完整 LoCoMo，并超过 token overlap 的 recall@5 `0.39`。
如果不能超过这个 baseline，本项目应降级为架构实验，不再按论文级检索方法推进。
