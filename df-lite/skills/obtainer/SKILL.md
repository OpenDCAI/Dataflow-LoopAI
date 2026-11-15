---
name: obtainer
description: Coordinate the data portion of a LoopAI loop from the outer agent, dispatching Acquisition and DataFlow and running full processing, L4 ingest and recipe export.
---

# Obtainer

这是外层的数据调度 skill。Acquisition 和 DataFlow worker 加载各自职责 skill，
不加载本文件。湖操作使用 `loopai-obtainercli dm --root <warehouse> ... --json`。

1. **准备湖。** 复用 warehouse，或 `dm init <warehouse>` 初始化。涉及评测集时，
   先将完整评测问题登记为 semantic contamination set，保护已有和后续训练数据。
2. **采集。** `acquisition_start` 接收 warehouse、目标和分析报告。worker 完成
   HF 搜索、按数据集的原生子 agent 分工、下载、归一化、串行 L3 入湖和索引。
   已有合适数据可直接选取，不必重复采集。
3. **召回。** 有 badcase 时运行 `recall-badcases --from <badcase_questions.jsonl>
   --out <recall_candidates.jsonl> --limit 6000`，逐题召回并合并去重。真实 BGE
   embedding 默认读 Starter `system.model.embedding`；服务失败应明确报错。
   cosine ≥ 0.95 的候选被剔除。只提供 badcase 时，保护范围仅覆盖这些题。
   用户指定文件或数据库资产时直接使用，不强求 Analyzer 或 benchmark。
4. **试跑。** `dataflow_start` 接收完整输入文件的绝对路径和目标。worker 固定
   输入快照、抽样试跑、生成修复 pipeline，并完成六维独立评审；至少 85 分且无红线。
   成功表示试跑交付通过，`l4_complete=false`。
5. **全量。** 读取 DataFlow `final_report.json` 中的 upstream 命令，由外层执行
   `dataflow_chunked_runner`。使用同一 pipeline 流式分块，不套 shell timeout。
   根据实际输出校验内容和数量，将结果作为独立数据集
   `ingest --quality-level L4 --stage sft`；保留原始 L3。
6. **导出。** recipe 选取 L4，依次 validate、plan、preview、export `--snapshot`。
   生产 SFT 必须是 L4 且满足 recipe target；数量不足则继续补数据或如实报告。
   普通 SFT 内容已经是三个字符串字段 `instruction/input/output`，input 可空，
   不配置异构源字段映射。交付实际导出文件、manifest、snapshot、数量和质量报告。

DataFlow 可以筛选、改写或生成新行；训练内容遵循用户目标和训练模板。源数据库保留
资产格式；Text2SQL 的数据库准备见 [专项参考](references/text2sql.md)，benchmark
题目、gold SQL 和预测不进入训练目标。

异步任务和反问续接遵循 [MCP 合同](../../docs/mcp.md)。命令见
[湖操作](../../docs/data.md)。规划模型默认 Starter codex，算子默认 Starter
rollout/medium；显式配置优先，允许同一模型承担不同角色。
