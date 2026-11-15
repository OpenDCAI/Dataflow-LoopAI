# 原始三源 Text2SQL 蒸馏

本流水线独立于旧的 `text2sql_pipeline` 合成流程，不改写问题、evidence、标准 SQL，
不做教师修题、候选投票或六维审核。最终数据由用户 review。

处理顺序：

```text
BIRD filtered TRAIN JSONL ─┐
SQaLe-2 TRAIN Parquet ─────┼→ 原始字段适配 → DataFlow 规则筛选 → 3,000 条候选
SpatialSQL dataset1 TXT ───┘                                      ↓
                   原始 question + evidence + schema → Qwen3-32B 原生 thinking
                                                                ↓
                 完整答案 → SQL 提取 → 只读执行 → 与原始标准 SQL 比较完整结果
                                                                ↓
                    拒绝不合格样本；输出 question/evidence/schema/完整 answer
```

## 算子和边界

- 原生 DataFlow `ContentNullFilter`：问题、evidence、schema、标准 SQL 非空。
- 原生 `WordNumberFilter`：英文问题至少 3 个、少于 256 个词。
- 原生 `HashDeduplicateFilter`：数据库路径、原问题和原 evidence 精确去重。
- 原生 `GeneralFilter`：拒绝占位 evidence、同一原始任务存在冲突标准答案的重复组。
- 自定义 DataFlow `InputBudgetFilter`：完整提示加至少 4K 输出余量不超过 16K。
- 原生 `PandasOperator` 执行固定 seed、按来源权重和可用量选 **3,000 条生成前候选**；
  不足直接报错，不复制补齐。默认权重 BIRD/SQaLe/SpatialSQL 为 70/28/2，可配置。
- 原生 DataFlow `PromptedGenerator`，配合原生 API serving 接口的专用子类。
  只传问题、evidence、schema；不传标准 SQL、查询结果、难度或评判提示。
- 自定义 DataFlow `SQLAnswerExtractionOperator`：只取 `</think>` 后唯一 SQL，
  允许最终回复保留原生说明文字；不从 CoT 中取草稿，不重写答案。
- 自定义 `SQLExecutionEquivalenceFilter`：SELECT/WITH、只读数据库、查询时间和完整结果行数上限。
  比较重复行、多列位置及 gold 的最外层 ORDER BY；浮点容差 1e-8；整数值精确比较。
  SpatialSQL 原生 SQL 备选答案允许匹配其中一个可执行的发布方标准答案。
  SQaLe 还要通过发布方保存的原始结果校验，防止数据库还原缺失导致伪匹配。
  空结果不作为足够的正确性证据，保守拒绝。超限拒绝，不截断比较。

该判别证明的是当前数据库上的执行结果等价，不是所有数据库上的形式等价；
也不证明 CoT 的每个文字论断正确，完整原文保留给用户审核。

## 三个源的原始字段

| 来源 | 问题 / evidence | 标准答案和数据库 |
|---|---|---|
| `birdsql/bird23-train-filtered` | 原生 `question`、`evidence` | 原生 `SQL` + 本地官方 TRAIN SQLite |
| `trl-lab/SQaLe-2-text-to-SQL-Queries` | 仅 `questions.evidence_supported`，按第一个原生 `, evidence: ` 分隔，保留两侧原文 | 原生 `sql`，配套 Schemas TRAIN 分片经发布方 SQaLe 0.2.0 库还原 |
| `beta512/SpatialSQL` dataset1 | 文本块的原生 `question`、`evidence`，空 evidence 不补写 | 原生 `SQL` 的 `%%%` 备选 + 对应 SQLite；支持 SpatiaLite |

schema 包含实际 DDL；BIRD 同时保留发布方原生列说明，SpatialSQL 保留原生 geometry 元数据。
SQaLe 的 schema 取发布方 `relevant_tables` 指定的完整表定义，不从 gold SQL 抽取表。
完整数据库保留用于执行。SpatialSQL 的原生 `name` 值映射以明确标注的原文注释放进 schema，
生成和最终训练样本均能看到；不混入、改写 evidence。两版 SpatialSQL 题目重合，只用 dataset1。
没有读取 BIRD dev/test 或 SQaLe test。

## 运行

配置实例：`outputs/text2sql_three_sources/config.json`，字段均为本地绝对路径，可复制修改。
下载只需执行一次；默认读取 SQaLe 的第一个 TRAIN 数据库分片，`--schema-shards` 可扩到 16。
SQaLe 库单独装在 `.runtime/extras/sqale`，空间扩展及依赖解包在
`.runtime/extras/spatialite`；启动脚本只为当前子进程设置库路径，不修改共享环境。

```bash
# 下载前按 AGENTS.md 检查本地代理，代理变量仅作用于下载命令。
env http_proxy=http://127.0.0.1:7890 https_proxy=http://127.0.0.1:7890 \
  scripts/run-text2sql-distill acquire

scripts/run-text2sql-distill prepare \
  --config outputs/text2sql_three_sources/config.json \
  --output outputs/text2sql_three_sources/prepared

# 每个来源各取两条，检查真实模型全链路。
scripts/run-text2sql-distill run \
  --prepared outputs/text2sql_three_sources/prepared \
  --output outputs/text2sql_three_sources/smoke --smoke-per-source 2

# 全量分成固定的 10 个 chunk，每个 300 条，顺序执行；chunk 内并发 64。
# 相同命令重启可恢复，已完成批次和已落盘回复不会重新请求。
scripts/run-text2sql-distill run-chunks \
  --prepared outputs/text2sql_three_sources/prepared \
  --output outputs/text2sql_three_sources/full_10chunks \
  --chunk-size 300 --expected-chunks 10 --batch-size 64
```

教师从 Starter 的 `rollout` 角色读取，必须为 `qwen3-32b`。并发上限 64，
`enable_thinking=true`。**16,384 是输入 + 原生 CoT + 最终 SQL 的总窗口**，
每条输出上限动态计算，没有另加 4K 输出上限。4K 只是输入筛选时的最低输出余量。
没有其他 LLM 评判调用。仅网络故障有限重试，错误和截断答案直接拒绝。

## 可审查产物

- `prepared/normalized.jsonl`：统一格式，保留来源字段和标准 SQL，供审计。
- `prepared/candidates.jsonl`：规则筛选后恰好 3,000 条。
- `prepared/manifest.json`：各阶段数量、输入文件/数据库/代码 SHA256、来源配置。
- `prepared/{adapter,rule}_rejections.jsonl`：读取失败或规则拒绝记录。
- `smoke` 或 `full` 下的 `final.jsonl`：仅保留通过样本，含 `id/source/question/evidence/schema/answer`。
- `execution_audit.jsonl`：每条提取 SQL、标准 SQL、执行和等价性结论、来源追踪。
- `rejected.jsonl`：失败答案和拒绝原因，均不进入最终训练输出。
- `requests/teacher_requests.jsonl`：实际提示、原始 API 双通道答案、finish_reason、token 用量，无密钥。
- `batches/`：生成、提取和完成判别的检查点；`progress.json` 持续更新。

`DATAFLOW_INPUT` 可替换为已规范化的来源 JSONL，`DATAFLOW_CACHE_DIR` 可设置 prepare 默认输出目录。
输入或代码发生变化时，必须用新的运行输出目录，避免混入旧批次。

全量目录的 `chunks.json` 固定 10 份输入和 ID，`chunks/chunk_01` 到 `chunk_10`
分别保存输入、逐条 API 回复、每 64 条的生成及判别检查点、独立 `final.jsonl`。
每次回复都 flush/fsync；JSON/JSONL 检查点临时写完并同步后原子替换。
截断的 API 日志末行会单独归档，已完整写入的回复继续复用。
顶层 `progress.json` 每 10 秒更新，`final.jsonl` 汇总已通过样本；汇总文件损坏时可由独立
chunk 结果重建。`runner.lock` 防止同一输出目录被两个进程同时执行。
