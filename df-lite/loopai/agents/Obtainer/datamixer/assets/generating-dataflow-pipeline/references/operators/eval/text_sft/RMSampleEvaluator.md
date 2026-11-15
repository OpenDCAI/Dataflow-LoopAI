# RMSampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 指令微调数据

基于人类偏好数据训练的奖励模型(OpenAssistant/reward-model-deberta-v3-large-v2)对文本质量进行打分，高分代表质量较高。模型输入为指令和响应文本对，输出0-1之间的奖励分数，反映人类对文本质量的偏好判断。
输入参数：
- instruction: 指令文本字符串
- output: 响应文本字符串
输出参数：
- float: 0-1之间的奖励分数，越高表示质量越好

## 导入与源码

```python
from dataflow.operators.text_sft.eval.rm_sample_evaluator import RMSampleEvaluator
```

源码：`dataflow/operators/text_sft/eval/rm_sample_evaluator.py:10`；SHA-256：`49713f3b8a662344a8a64f6f96c734e461a61fd8694403f6f204027d41c0d832`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
RMSampleEvaluator(device='cuda', model_cache_dir='./dataflow_cache')
run(storage: DataFlowStorage, input_instruction_key: str='instruction', input_output_key: str='output', output_key: str='RMScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_instruction_key` | `'instruction'` |
| `input_output_key` | `'output'` |
| `output_key` | `'RMScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`torch`, `transformers`。
