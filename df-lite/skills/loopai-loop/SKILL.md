---
name: loopai-loop
description: Coordinate the complete evaluation, analysis, data acquisition, L4 processing, training and reevaluation loop from the outer Codex agent using five asynchronous MCP workers.
---

# LoopAI loop

这是外层调度 skill。外层 Codex 保持目标、轮次和产物上下文，直接调用五类 MCP
worker：Judger、Analyzer、Acquisition、DataFlow、Trainer。每个 worker 是独立
Codex CLI 进程，加载自己的职责 skill。没有额外的 orchestrator agent。

## 完整流程

1. 明确目标、训练底座、评测集、数据规模和可用资源，记录本轮工作目录。
   优先续用有效产物；已有 Analyzer 报告时从数据流程开始。
2. `judger_start` 评测基线模型，保存指标、逐题预测和评测输入来源。
3. `analyzer_start` 分析评测报告，产出能力缺口、badcase 和采集方向。
4. 按 [Obtainer 调度 skill](../obtainer/SKILL.md) 串联 Acquisition、真实 embedding
   召回、DataFlow 试跑、外层全量处理、L4 入湖、recipe 导出和 snapshot。
   没有 benchmark 的数据任务可直接从这里开始。
5. `trainer_start` 接收最终导出的训练文件、底座、训练环境、设备和配置目标。
   Trainer 准备最终 YAML 与摘要；现有授权覆盖本轮时继续，否则通过 needs_input
   反问外层。外层保留已经取得的授权，必要时再向用户确认。
6. Trainer 用准备好的 YAML 和 SHA256 执行，保留持久 worker、训练日志和 checkpoint。
   读取实际终态及 checkpoint，不能把进程启动成功当成训练完成。
7. `judger_start` 评测本轮产出的确切 checkpoint；`analyzer_start` 对比基线和本轮结果。
   根据目标、收益和资源决定下一轮或结束，报告最终模型、数据 snapshot、指标和路径。

## 异步调度

`*_start` 立即返回 job_id。持久保存 job_id，再调用 `*_status`；以 `task_state`
判断任务是否结束。queued/running 的 `status=success` 只代表工具请求成功。

- `needs_input`：读取 questions，以当前 input_request_id 和全部答案调用 `*_respond`，
  续接同一 Codex 会话。能从目标和已有授权判断的问题由外层回答。
- `failed`：MCP `isError=true`，查看 error.reason 和 details_path，再决定 retry 或换方案。
- `cancelled`：保留已有产物；取消 Trainer 同时处理它拥有的训练进程组。
- `success`：读取完整报告和下游所需产物，不把几句话的 summary 当成完整证据。

工具细节见 [MCP 合同](../../docs/mcp.md)。worker 内部分工使用各自 Codex 进程的
原生子 agent；外层直接分发这五类任务，不在 worker 里再启动嵌套 Codex CLI/MCP。
