# LangkitSampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 通用文本质量与清洗

使用Langkit工具包计算文本统计信息，帮助评估文本结构复杂性和可读性。提取多种语言特征，包括句子长度、词汇多样性、情感倾向等。

输出参数：
- LangkitNumSentencesScore: 句子数量
- LangkitNumWordsScore: 单词数量
- LangkitAvgWordLengthScore: 平均单词长度
- LangkitFleschReadingEaseScore: 可读性评分（Flesch公式）
- LangkitSentimentScore: 情感倾向（-1到1之间）

## 导入与源码

```python
from dataflow.operators.general_text.eval.langkit_sample_evaluator import LangkitSampleEvaluator
```

源码：`dataflow/operators/general_text/eval/langkit_sample_evaluator.py:10`；SHA-256：`b0846f8e1bd37c1b13ac734fbbc71c856961c6735b049a3b199c4f2b7aaaa69c`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
LangkitSampleEvaluator()
run(storage: DataFlowStorage, input_key: str)
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`langkit`, `pandas`, `tqdm`。
