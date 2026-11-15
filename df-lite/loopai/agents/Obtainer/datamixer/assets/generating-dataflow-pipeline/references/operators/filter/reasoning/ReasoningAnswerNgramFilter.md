# ReasoningAnswerNgramFilter

[返回领域目录](index.md) · 过滤与选样 / 数学与通用推理

该算子基于 n-gram 重复率过滤答案，支持中英文：
- 若文本包含中文：使用“字符 n-gram”来度量重复度；
- 若文本不含中文：使用“英文单词 n-gram”来度量重复度。

输入参数：
- min_score：最小可接受分数（0~1，越低表示越重复）
- max_score：最大可接受分数（0~1）
- ngrams：n-gram 的窗口大小

输出行为：
- 计算每条样本的重复度分数 repetition_score ∈ [0, 1]
- 仅保留分数在 [min_score, max_score] 区间内的样本。

## 导入与源码

```python
from dataflow.operators.reasoning.filter.reasoning_answer_ngram_filter import ReasoningAnswerNgramFilter
```

源码：`dataflow/operators/reasoning/filter/reasoning_answer_ngram_filter.py:13`；SHA-256：`0982b24f996236602e442951a462eafeddb102efe90c92c164fa8d494b0c1d79`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
ReasoningAnswerNgramFilter(min_score: float=0.1, max_score: float=1.0, ngrams: int=5)
run(storage: DataFlowStorage, input_question_key: str='instruction', input_answer_key: str='generated_cot') -> list
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_question_key` | `'instruction'` |
| `input_answer_key` | `'generated_cot'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[input_question_key, input_answer_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`, `pandas`。
