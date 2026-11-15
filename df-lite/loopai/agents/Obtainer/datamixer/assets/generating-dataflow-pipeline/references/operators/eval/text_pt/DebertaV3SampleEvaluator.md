# DebertaV3SampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 预训练文本

基于Nvidia Deberta V3模型的质量分类器，用于评估文本质量并返回分类结果。
输入参数：
- model_name：预训练模型名称
- model_cache_dir：模型缓存目录，默认为'./dataflow_cache'
- device：计算设备，默认为'cuda'
- input_key：输入文本字段名
- output_key：输出分类结果字段名，默认为'Debertav3Score'
输出参数：
- 包含文本质量分类结果的DataFrame

## 导入与源码

```python
from dataflow.operators.text_pt.eval.debertav3_sample_evaluator import DebertaV3SampleEvaluator
```

源码：`dataflow/operators/text_pt/eval/debertav3_sample_evaluator.py:12`；SHA-256：`eb9852b32538feacdc7ba442cf9b4333b0fe393e01ca74e5bdef95bf16a33359`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
DebertaV3SampleEvaluator(model_name, model_cache_dir='./dataflow_cache', device='cuda')
run(storage: DataFlowStorage, input_key: str, output_key: str='Debertav3Score')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'Debertav3Score'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`huggingface_hub`, `torch`, `tqdm`, `transformers`。
