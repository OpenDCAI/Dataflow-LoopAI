# LangkitFilter

[返回领域目录](index.md) · 过滤与选样 / 通用文本质量与清洗

基于LangkitScorer打分器的得分对数据进行过滤。使用Langkit工具包计算11种文本统计信息，帮助评估文本结构复杂性和可读性。
输入参数：
- min_scores：各指标的最小阈值字典，包含11个语言统计指标
- max_scores：各指标的最大阈值字典，包含11个语言统计指标
- metrics_to_keep：需要保留的评估指标列表
输出参数：
- 过滤后的DataFrame，仅保留所有指标都在指定范围内的文本
- 返回包含各指标标签字段名的列表

## 导入与源码

```python
from dataflow.operators.general_text.filter.langkit_filter import LangkitFilter
```

源码：`dataflow/operators/general_text/filter/langkit_filter.py:10`；SHA-256：`40eb1c0fe5e9f4aac4f83f325545fc79837e7c2554576cbf3ee220ea67b9ad7d`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
LangkitFilter(min_scores={'flesch_reading_ease': 0, 'automated_readability_index': 0, 'aggregate_reading_level': 0, 'syllable_count': 32.0, 'lexicon_count': 23.0, 'sentence_count': 1.0, 'character_count': 118.0, 'letter_count': 109.0, 'polysyllable_count': 0.0, 'monosyllable_count': 13.0, 'difficult_words': 4.0}, max_scores={'flesch_reading_ease': 100, 'automated_readability_index': 100, 'aggregate_reading_level': 100, 'syllable_count': 2331.9, 'lexicon_count': 1554.0, 'sentence_count': 89.1, 'character_count': 7466.3, 'letter_count': 7193.0, 'polysyllable_count': 216.4, 'monosyllable_count': 1044.1, 'difficult_words': 213.4}, metrics_to_keep: list=['flesch_reading_ease', 'automated_readability_index', 'aggregate_reading_level', 'syllable_count', 'lexicon_count', 'sentence_count', 'character_count', 'letter_count', 'polysyllable_count', 'monosyllable_count', 'difficult_words'])
run(storage: DataFlowStorage, input_key: str, output_keys: list=['flesch_reading_ease', 'automated_readability_index', 'aggregate_reading_level', 'syllable_count', 'lexicon_count', 'sentence_count', 'character_count', 'letter_count', 'polysyllable_count', 'monosyllable_count', 'difficult_words'])
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_keys` | `['flesch_reading_ease', 'automated_readability_index', 'aggregate_reading_level', 'syllable_count', 'lexicon_count', 'sentence_count', 'character_count', 'letter_count', 'polysyllable_count', 'monosyllable_count', 'difficult_words']` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[f'{label}_label' for label in self.output_keys]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`, `pandas`。
