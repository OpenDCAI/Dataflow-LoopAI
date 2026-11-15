# CodeDocumentQualitySampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 代码

基于综合文档级质量指标评估代码样本，包括内容长度、重复模式、字符组成和文本熵值。

评估指标：
- CodeDocumentQualityCharCount: 字符数
- CodeDocumentQualityWordCount: 词数
- CodeDocumentQualityDuplicateLinesRatio: 重复行比例
- CodeDocumentQualityDuplicateNgramRatio: n-gram重复比例
- CodeDocumentQualityCurlyBracketRatio: 花括号比例
- CodeDocumentQualityAllCapsRatio: 全大写单词比例
- CodeDocumentQualityEntropy: 单字符熵值
- CodeDocumentQualityScore: 综合文档质量得分 (0-1，1表示通过所有质量检查)

输入要求：需要包含'text'、'filename'、'language'列

输出参数：
- 各种质量指标的数值
- CodeDocumentQualityScore: 综合文档质量得分

## 导入与源码

```python
from dataflow.operators.code.eval.code_document_quality_sample_evaluator import CodeDocumentQualitySampleEvaluator
```

源码：`dataflow/operators/code/eval/code_document_quality_sample_evaluator.py:14`；SHA-256：`ede8b91c2d53784780cf99631ce82d6e22fa926e1fe61def8f461f380855c065`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
CodeDocumentQualitySampleEvaluator(thresholds: Dict[str, Any]=None)
run(storage: DataFlowStorage, input_key: str)
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |

## 执行与返回

Execute document quality evaluation operation.

Args:
    storage: Data storage object
    input_key: Key name for input data

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`, `tqdm`。
