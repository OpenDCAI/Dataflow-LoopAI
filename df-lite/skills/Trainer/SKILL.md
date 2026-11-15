---
name: trainer
description: Prepare exact training YAML, run LLaMA-Factory SFT or Verl GRPO through a persistent worker, and inspect real checkpoints and metrics inside the Trainer MCP worker.
---

# Trainer

接收本轮导出的数据、训练底座、训练环境、设备和目标。Codex worker 决定配置，
Python helper 负责数据检查、模板落盘、摘要校验、持久训练进程和结果读取。
SFT 使用 LLaMA-Factory，GRPO 使用 Verl；训练框架运行在任务指定的环境。

1. 根据目标准备 YAML 模板，放到 `train_input_config_template_path`。调用
   `loopai.skills.Trainer.prepare(state=..., thread_id=..., output_dir=...)`。
   state 中 `trainer` 指定 `train_framework`、`train_stage`、
   `train_input_dataset_path`、`train_input_model_name`、任务说明、框架目录/环境和设备。
   现有 Starter YAML 可通过 config_path 传入。配置 API 见 [参数参考](references/runtime.md)。
2. 读取 `result['trainer']['trainer_result']['data']` 的最终 config_path、完整
   config_yaml、config_sha256、trainer_version_id。
3. 调用 `run_prepared(prepared_config_path=..., version_id=...,
   state=..., thread_id=..., output_dir=...)`。使用准备时的同一
   task/output/version。
4. 使用 persistent worker；调用方断开不会丢失训练状态。读取 run_state、worker
   结果和日志，确认实际成功及 checkpoint，再返回最终结果。失败给出具体原因。
5. 用 `analyze_results` 检查本地指标和 checkpoint，必要时导出 Verl actor。
   报告训练配置、数据、资源、最终模型路径和已知局限；模型评测交给外层 Judger。

Qwen3 的输出头及 EOS 处理使用现有检查 helper；LoRA/OFT 配置需要可训练的
lm_head，并检查实际监督结束符。GRPO 在准备阶段完成数据适配、确定性验证集划分
与 reward 合同检查；奖励选择不明时向外层反问。

Trainer 预设用 `trainer_presets` 或 `Trainer.list_training_presets()` 查看，按目标数据画像选择。
Text2SQL 推理数据使用 16 epoch 的 LoRA 预设；纯 SQL 非推理数据使用 3 epoch
的全参数 FSDP 预设。两个预设各用自己的 token 格式和 EOS。FSDP 卡片直接生成
配置、token 数据和 torchrun 命令；详见[参数参考](references/runtime.md#text2sql-训练卡片)。

训练底座与模型池中的 codex 规划模型是两个概念，不能互相替换。MCP supervisor
负责反问与续接，不等待交互 stdin。summary 保持简短，完整证据写文件。
