# LexicalDiversitySampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 通用文本质量与清洗

使用MTLD（词汇多样性测量）和HDD（移动平均类型-标记比）方法计算文本词汇多样性。

功能说明：
- MTLD（词汇多样性测量）：通过计算维持特定TTR阈值所需的单词数量来评估词汇多样性
- HDD（移动平均类型-标记比）：基于样本的词汇丰富度估计

输入要求：文本长度需大于50个单词

输出参数：
- LexicalDiversityMTLDScore: MTLD多样性得分（值越高表示多样性越好）
- LexicalDiversityHD-DScore: HDD多样性得分（值越高表示多样性越好）

## 导入与源码

```python
from dataflow.operators.general_text.eval.lexical_diversity_sample_evaluator import LexicalDiversitySampleEvaluator
```

源码：`dataflow/operators/general_text/eval/lexical_diversity_sample_evaluator.py:93`；SHA-256：`f6026e6d27136231d2a2f9272c4573f6a152bbf7688afc85f972ec871345e8e1`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
LexicalDiversitySampleEvaluator()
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

`tqdm`。
