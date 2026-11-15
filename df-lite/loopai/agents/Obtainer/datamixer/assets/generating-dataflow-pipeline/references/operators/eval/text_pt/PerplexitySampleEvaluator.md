# PerplexitySampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 预训练文本

基于Huggingface语言模型计算文本的困惑度(Perplexity)，困惑度越低表示文本的流畅性和可理解性越高。输入参数：
- model_name：Huggingface模型路径或名称
- device：模型运行设备
输出参数：
- float: 困惑度值，越低表示文本流畅性越好

## 导入与源码

```python
from dataflow.operators.text_pt.eval.perplexity_sample_evaluator import PerplexitySampleEvaluator
```

源码：`dataflow/operators/text_pt/eval/perplexity_sample_evaluator.py:10`；SHA-256：`a787de9516baebb27f4220c90ba4b403720e832e020f06a7a35df0b9c1876b1e`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
PerplexitySampleEvaluator(model_name: str='gpt2', device='cuda')
run(storage: DataFlowStorage, input_key: str='raw_content', output_key: str='PerplexityScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'raw_content'` |
| `output_key` | `'PerplexityScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`torch`, `tqdm`, `transformers`。
