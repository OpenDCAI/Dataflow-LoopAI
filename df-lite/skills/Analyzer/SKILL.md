---
name: analyzer
description: Analyze supplied evaluation predictions and reports, compare rounds, and produce evidence-backed capability buckets, badcases and acquisition targets inside the Analyzer MCP worker.
---

# Analyzer

读取任务中的评测报告、逐题预测、参考答案和可用的上一轮结果。直接用 Codex 的
文件、执行和原生子 agent 能力完成分析。需要特定 benchmark 的评分时使用其实际
评测器；不要调用不存在的 benchmark registry 或旧 worker。

按能力和数据需求归纳问题，区分模型失败、数据/提示问题、服务失败和评测误差。
采集方向应能指向可获取的数据类型；不要仅用 syntax/logic/runtime/assertion 等
失败标签充当能力分类。需要时参考 [能力分类](BUCKET_STRATEGY.md)。

在指定 output_dir 写入：

- `final_report.json`：输入来源、实际指标、与基线的差异、能力缺口、证据路径和采集建议。
- `badcase_questions.jsonl`：需要召回的错误问题及稳定标识；保留题目语义，答案只作分析。
- 完整分析报告及必要的逐题证据；引用真实文件路径，不推测缺失指标。

已有分析足够时可复用产物并说明。关键信息缺失且无法从文件推断时，通过 MCP
needs_input 向外层提问。返回约定结果 JSON，summary 简述结论和产物位置，
details_path 指向完整报告。外层负责采集、数据加工、训练及是否开始下一轮。
