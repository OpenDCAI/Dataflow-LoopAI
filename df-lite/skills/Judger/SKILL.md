---
name: judger
description: Evaluate a specified model or checkpoint on the supplied benchmark, preserving actual per-example predictions, metrics and evaluator provenance inside the Judger MCP worker.
---

# Judger

按任务指定的模型/checkpoint、benchmark、数据、提示模板和推理参数执行评测。
直接使用 benchmark 的实际评测器和 Codex 原生工具；可以按 benchmark 用原生子
agent 分工。基线和新模型对比时保持可比的评测输入、提示和评分口径。

优先使用提供的服务或评测脚本。没有推理服务但已授权准备服务时，在指定训练/推理
环境中部署所需模型并保留启动日志；缺少资源或配置则向外层 needs_input。
不要将服务错误计为模型能力错误，也不要用推测结果替代真实执行。

BIRD Text2SQL 可调用 `loopai.skills.Judger.bird_text2sql.evaluate`，参数为
`data_path, db_root, url, model, output_dir`，它负责 HTTP 生成、SQLite 执行和结果比较。
这是单项评测辅助代码，其他 benchmark 使用自己的评测器。

## 内置评测器与预设

先调用 `judger_evaluators` 查看内置入口。现有 BIRD 官方 EX 和 LiveCodeBench
Code Generation、Code Execution、Test Output Prediction、单轮 Self Repair。
`judger_start` 可传 `evaluator` 和 `eval_config`；评测 checkpoint 写在
`eval_config.model`，顶层 `model` 仍是 Codex worker 的模型提供方配置。
注册的 LCB 任务默认给24小时运行预算，调用者可显式调整 `timeout_seconds`；
原有其他 Judger 任务仍默认1小时。中断后使用相同契约恢复，不能重新采样已有答案。

LCB 统一使用 `loopai.skills.Judger.livecodebench.evaluate`。例如：

```python
from loopai.skills.Judger.livecodebench import evaluate
evaluate(scenario="codeexecution", model="/models/merged-checkpoint",
         data_path="/data/execution-v2.jsonl", output_dir="/results/lcb-codeexecution",
         gpus=[6])
```

`data_path` 是本地官方 JSON/JSONL/Parquet 导出；不隐式下载。Code Execution
479条、Test Output Prediction442条、release_v6 Code Generation/Self Repair1055条。
`scenario` 为 `codeexecution`、`testoutputprediction`、`codegeneration`、`selfrepair`。
提供 `predictions` 时只复判已有 raw JSONL，不使用 GPU；Self Repair 还必须提供
`initial_predictions`，以官方首轮结果生成真实反馈，并原样保留首轮成功答案。
每条已有输出要有唯一、匹配 benchmark 的 `id` 和原始 `raw_prediction`。

正常预设固定使用旧的官方 `VLLMRunner.run_batch`、关闭 prefix caching、32题批次、
每模型单GPU、32K总上下文、16K输出、seed42/n1/temperature0.6/top-p0.95/top-k20。
微调Qwen3默认使用官方消息+tokenizer模板+native `<think>`；Base评测显式指定
`native_thinking=False`，使用对应官方 completion 提示。必须指定空闲 GPU，
入口会取得已有 GPU claim 锁，不能停掉占用者；可以用多个独立任务并发。
模型加载后验证完整 lm_head，再进行正式生成。不要替换为临时逐步提交生成器，
也不要将 prefix caching 打开后仍标为此预设。

使用固定官方源码 commit `28fef95ea8c9f7a547c8329f2cd3d32b92c1fa24`，
整个原始输出直接交给官方提取器；不能先删 thinking 再提取。执行使用隔离进程和
官方检查函数；服务、依赖、GPU或隔离错误是基础设施失败，不能计成模型答错。
`diagnostic_limit` 只能用于显式诊断，不能当完整基准分数。已有输出的生成方式
未经验证时报告保留 `generation_profile_verified=False`，不能声称完成了正常生成。
输入、采样、runtime资产和输出均留SHA；同一目录恢复时必须保持同一契约。
程序入口也可用 `python -m loopai.skills.Judger.livecodebench --help`。

在指定 output_dir 写 `final_report.json`，包含实际评测模型/checkpoint、数据来源、
运行命令或配置、指标、样本数量、异常及逐题结果路径。保留预测、参考与评分证据，
供 Analyzer 使用。返回 MCP 结果 JSON；完整日志/报告放到 details_path。

外层负责误差归因、数据计划、训练和循环决策；本 worker 交付本次评测结果。

### 数学和通用推理补充基准

`judger_evaluators` 提供 `reasoning-olympiadbench-math32k-v1`、`reasoning-minerva-math32k-v1`、
`reasoning-mmlu-pro-math32k-v1`、`reasoning-supergpqa-math32k-v1` 和 `reasoning-bbeh-math32k-v1`。
共用 `loopai.skills.Judger.reasoning_benchmarks.evaluate`。指定本地已合并的 checkpoint、
冻结 JSONL、同目录 `manifest.json`、输出路径和两个空闲 GPU。程序入口也可用
`python -m loopai.skills.Judger.reasoning_benchmarks --help`。
默认 32K 总上下文、16K 输出、原生思考、TP2、seed42、n1、temperature0.6、top-p0.95、top-k20。
OlympiadBench 为英文纯文本竞赛数学客观题，Minerva 为 OCW 原题。两项沿用现行数学提示和 Math-Verify。
MMLU-Pro 和 SuperGPQA 按官方选项字母判分。BBEH 使用固定版本官方答案判分函数，
并报告 23 个任务准确率的调和平均。报告保留截断计数、逐题答案、完成收据和 SHA256。
恢复原输出目录时复用已经提交的生成记录。调用者可以按题量设置 `timeout_seconds`。
