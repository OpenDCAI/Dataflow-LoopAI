# DeitaComplexitySampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 指令微调数据

基于Llama模型的Deita指令复杂性评估器，通过生成1-6分的复杂性评分评估指令难度。
输入参数：
- device：计算设备，默认为'cuda'
- model_cache_dir：模型缓存目录，默认为'./dataflow_cache'
- max_length：最大序列长度，默认为512
- input_instruction_key：指令文本字段名，默认为'instruction'
- input_output_key：输出文本字段名，默认为'output'
- output_key：输出得分字段名，默认为'DeitaComplexityScore'
输出参数：
- 包含指令复杂性评分的DataFrame（1-6分）

## 导入与源码

```python
from dataflow.operators.text_sft.eval.deita_complexity_sample_evaluator import DeitaComplexitySampleEvaluator
```

源码：`dataflow/operators/text_sft/eval/deita_complexity_sample_evaluator.py:12`；SHA-256：`0b2c1e187d2fc3b90f14b4fe2da12ea7878d5da2d362f01f6ea84a6e7f5f38ca`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
DeitaComplexitySampleEvaluator(device='cuda', model_cache_dir='./dataflow_cache', max_length=512)
run(storage: DataFlowStorage, input_instruction_key: str='instruction', input_output_key: str='output', output_key: str='DeitaComplexityScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_instruction_key` | `'instruction'` |
| `input_output_key` | `'output'` |
| `output_key` | `'DeitaComplexityScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`, `scipy`, `torch`, `tqdm`, `transformers`。
