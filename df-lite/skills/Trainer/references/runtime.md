# Trainer inputs

```python
from loopai.skills import Trainer

state = {
    "trainer": {
        "train_framework": "llamafactory",
        "train_stage": "sft",
        "train_input_dataset_path": "/absolute/export/train.jsonl",
        "train_input_model_name": "/absolute/models/base",
        "train_input_task_description": "本轮训练目标",
        "train_input_config_template_path": "/absolute/training-template.yaml",
        "llamafactory_dir": "/absolute/LLaMA-Factory",
        "llamafactory_env_path": "/absolute/training-env/bin",
        "CUDA_VISIBLE_DEVICES": "0,1",
    }
}
prepared = Trainer.prepare(state=state, thread_id="round-1", output_dir="/absolute/run")
config = prepared["trainer"]["trainer_result"]["data"]
# 根据当前授权处理最终 YAML，再使用同一 task/output/version 执行。
result = Trainer.run_prepared(
    prepared_config_path=config["config_path"],
    expected_config_sha256=config["config_sha256"],
    version_id=config["trainer_version_id"],
    state=state, thread_id="round-1", output_dir="/absolute/run",
)
```

GRPO 将 train_framework/train_stage 改为 verl/grpo，提供 verl_dir、verl_env_path、
train/validation Parquet，或 verl_source_dataset_path 指向待适配 JSON/JSONL。
JSON 到 Parquet 的转换需要 pyarrow。`verl_reward_mode` 可用 auto/preset/custom；
preset 选择维护中的奖励实现，custom 指定 verl_reward_function_path/name/kwargs。
模板示例位于 `loopai/skills/Trainer/templates/verl_grpo.yaml`。

配置优先级为 kwargs > 环境变量 > state > Starter 配置 > 默认值。任务和训练状态
保存在 job/output 文件中，无需 API 数据库或 Configer。资源与训练路径用绝对路径；
具体参数可读取 `loopai/skills/Trainer/runtime_config.py`。

## Text2SQL 训练卡片

通过 MCP `trainer_presets` 或 Python `Trainer.list_training_presets()` 查询。
卡片仅在明确选用时生效；普通 Trainer 默认配置照旧。

| ID | 数据画像 | 方法 | LR / 轮数 | 两卡有效 batch | 监督格式 |
|---|---|---|---|---|---|
| `text2sql_reasoning_16epoch` | 推理数据（答案包含推理链和 SQL） | LoRA r16 α32 + 完整 lm_head | 2e-5 / 16 | 2×2×4 = 16 | Qwen3 ChatML，EOS 151645，16K |
| `text2sql_completion_3epoch` | 非推理数据（答案只有 SQL） | 全参数 SFT，FSDP FULL_SHARD | 1e-5 / 3 | 2×1×6 = 12 | plain completion，EOS 151643，32K |

用法：

```python
from loopai.skills import Trainer

prepared = Trainer.prepare_training_preset(
    "text2sql_completion_3epoch",
    dataset_path="/absolute/train_plain.jsonl",
    model_path="/absolute/Qwen3-8B-Base",
    run_dir="/absolute/new-run",
    devices="0,1",
)
```

非推理卡片接受带 `sample_id`、`prompt`、`response` 的 JSONL。准备时验证
没有 chat/think token 和截断、附加并监督恰好一个 EOS，并返回冻结的 config、
SHA-256、token 清单、`command` 和 `environment`。应用环境字段并在当前训练
环境中执行命令；最长样本的两步显存预检可在命令尾加 `--smoke`。正式训练
每轮导出可推理 checkpoint，最后一轮额外保存 FP32 权重、优化器和 RNG。
调用方负责 GPU 预留、后台执行和评测。评测应使用训练时相同的纯文本 prompt。

推理卡片接受 Alpaca JSON/JSONL，返回带 LLaMA-Factory 模板路径的 `state`
片段。填写所用 LLaMA-Factory 环境后，传给 `Trainer.prepare` /
`Trainer.run_prepared`；GPU 必须与卡片约定的两卡一致。保留原生 reasoning
内容和 Qwen3 chat EOS。两张卡片都只监督目标。
