# PairQualSampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 预训练文本

基于BGE模型和GPT成对比较数据训练的文本质量评分器，支持中英文输入。通过对文本进行单样本评估，返回0-1之间的质量分数，分数越高表示文本质量越好。模型分为英文版本(zks2856/PairQual-Scorer-en)和中文版本(zks2856/PairQual-Scorer-zh)。
输入参数：
- text: 待评估的文本字符串
- lang: 语言类型，可选'en'或'zh'
输出参数：
- float: 0-1之间的质量分数，越高表示质量越好

## 导入与源码

```python
from dataflow.operators.text_pt.eval.pair_qual_sample_evaluator import PairQualSampleEvaluator
```

源码：`dataflow/operators/text_pt/eval/pair_qual_sample_evaluator.py:12`；SHA-256：`03c1002ecedfd46ce26ff479b688cb591af48f9675eb25a107ace8bea18c8a2a`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
PairQualSampleEvaluator(model_cache_dir: str='./dataflow_cache', device='cuda', lang='en', max_length=512)
run(storage: DataFlowStorage, input_key: str, output_key: str='PairQualScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'PairQualScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`, `torch`, `tqdm`, `transformers`。
