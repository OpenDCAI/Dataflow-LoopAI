# AgenticRAGQAF1SampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 文档证据与多跳 RAG

该算子用于计算预测答案与参考答案（Ground Truth）之间的 F1 分数。它通过词袋模型（Token-based）评估文本相似度，支持答案归一化及多参考答案匹配。

输入参数：
- input_prediction_key: 预测答案字段名（默认值："refined_answer"）
- input_ground_truth_key: 参考答案字段名，支持字符串或列表（默认值："golden_doc_answer"）
- output_key: 输出 F1 分数字段名（默认值："F1Score"）

## 导入与源码

```python
from dataflow.operators.agentic_rag.eval.agenticrag_qaf1_sample_evaluator import AgenticRAGQAF1SampleEvaluator
```

源码：`dataflow/operators/agentic_rag/eval/agenticrag_qaf1_sample_evaluator.py:13`；SHA-256：`cc8106fa63874734a25f4959e72a9528cac9ce6f4afeeaf084a6f94048e383de`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
AgenticRAGQAF1SampleEvaluator()
run(storage: DataFlowStorage, input_prediction_key: str='refined_answer', input_ground_truth_key: str='golden_doc_answer', output_key: str='F1Score')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_prediction_key` | `'refined_answer'` |
| `input_ground_truth_key` | `'golden_doc_answer'` |
| `output_key` | `'F1Score'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`, `tqdm`。
