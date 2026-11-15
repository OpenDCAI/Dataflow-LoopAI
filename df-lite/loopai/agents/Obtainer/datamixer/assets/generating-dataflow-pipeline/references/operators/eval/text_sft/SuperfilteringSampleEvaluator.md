# SuperfilteringSampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 指令微调数据

使用Superfiltering方法评估指令的跟随难度，基于GPT-2模型计算条件困惑度与独立困惑度的比值，得分越高表示指令越难跟随。该方法通过比较指令条件下的响应困惑度与独立响应困惑度，评估指令的清晰度和跟随难度。
输入参数：
- instruction: 指令文本
- input_text: 输入文本（可选）
- output: 响应文本
输出参数：
- float: 困惑度比值，越高表示指令跟随难度越大

## 导入与源码

```python
from dataflow.operators.text_sft.eval.superfiltering_sample_evaluator import SuperfilteringSampleEvaluator
```

源码：`dataflow/operators/text_sft/eval/superfiltering_sample_evaluator.py:14`；SHA-256：`c867c2570ea8c6b9464c5efd22ffa8253e190945b935186f177f65772180b5bb`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
SuperfilteringSampleEvaluator(device='cuda', model_cache_dir='./dataflow_cache', max_length=512)
run(storage: DataFlowStorage, input_instruction_key: str='instruction', input_input_key: str=None, input_output_key: str='output', output_key: str='SuperfilteringScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_instruction_key` | `'instruction'` |
| `input_input_key` | `None` |
| `input_output_key` | `'output'` |
| `output_key` | `'SuperfilteringScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`, `torch`, `tqdm`, `transformers`。
