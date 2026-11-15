# TextbookSampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 预训练文本

基于FastText分类器(kenhktsui/llm-data-textbook-quality-fasttext-classifer-v2)评估文本的教育价值，将文本分为低(Low)、中(Mid)、高(High)三个等级，并映射为1.0、3.0、5.0的分数。适用于筛选适合作为教材的高质量文本内容。
输入参数：
- text: 待评估的文本字符串
输出参数：
- float: 教育价值分数，可能值为1.0(低)、3.0(中)、5.0(高)

## 导入与源码

```python
from dataflow.operators.text_pt.eval.textbook_sample_evaluator import TextbookSampleEvaluator
```

源码：`dataflow/operators/text_pt/eval/textbook_sample_evaluator.py:13`；SHA-256：`b686389d34fb35a7ecf564cda9a179b4d116d57df410942d1c9f6f04bb21c9d4`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
TextbookSampleEvaluator(model_cache_dir='./dataflow_cache')
run(storage: DataFlowStorage, input_key: str, output_key: str='TextbookScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'TextbookScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`fasttext`, `huggingface_hub`, `numpy`, `tqdm`。
