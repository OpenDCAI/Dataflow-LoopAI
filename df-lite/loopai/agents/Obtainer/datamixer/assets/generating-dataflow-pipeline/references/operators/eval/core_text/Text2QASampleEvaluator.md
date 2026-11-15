# Text2QASampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 通用文本与 QA / 检索

该算子用于为给的的文档片段生成种子QA对打分

输入参数：
- input_question_key: Field name containing the generated question
- input_answer_key: Field name containing the generated answer
- output_question_quality_key: Field name containing the question quality grade
- output_question_quality_feedback_key: Field name containing the question quality feedback
- output_answer_alignment_key: Field name containing the answer alignment grade
- output_answer_alignment_feedback_key: Field name containing the answer alignment feedback
- output_answer_verifiability_key: Field name containing the answer verifiability grade
- output_downstream_value_key: Field name containing the downstream value grade
- output_downstream_value_feedback_key: Field name containing the downstream value feedback

## 导入与源码

```python
from dataflow.operators.core_text.eval.text2qa_sample_evaluator import Text2QASampleEvaluator
```

源码：`dataflow/operators/core_text/eval/text2qa_sample_evaluator.py:24`；SHA-256：`6374c797aa73440ff53536fd42ffa980f05cfeed9791abb5bf9c12bc5ed7c2b9`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
Text2QASampleEvaluator(llm_serving: LLMServingABC)
run(storage: DataFlowStorage, input_question_key: str='generated_question', input_answer_key: str='generated_answer', output_question_quality_key: str='question_quality_grades', output_question_quality_feedback_key: str='question_quality_feedbacks', output_answer_alignment_key: str='answer_alignment_grades', output_answer_alignment_feedback_key: str='answer_alignment_feedbacks', output_answer_verifiability_key: str='answer_verifiability_grades', output_answer_verifiability_feedback_key: str='answer_verifiability_feedbacks', output_downstream_value_key: str='downstream_value_grades', output_downstream_value_feedback_key: str='downstream_value_feedbacks')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_question_key` | `'generated_question'` |
| `input_answer_key` | `'generated_answer'` |
| `output_question_quality_key` | `'question_quality_grades'` |
| `output_question_quality_feedback_key` | `'question_quality_feedbacks'` |
| `output_answer_alignment_key` | `'answer_alignment_grades'` |
| `output_answer_alignment_feedback_key` | `'answer_alignment_feedbacks'` |
| `output_answer_verifiability_key` | `'answer_verifiability_grades'` |
| `output_answer_verifiability_feedback_key` | `'answer_verifiability_feedbacks'` |
| `output_downstream_value_key` | `'downstream_value_grades'` |
| `output_downstream_value_feedback_key` | `'downstream_value_feedbacks'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[output_question_quality_key, output_question_quality_feedback_key, output_answer_alignment_key, output_answer_alignment_feedback_key, output_answer_verifiability_key, output_answer_verifiability_feedback_key, output_downstream_value_key, output_downstream_value_feedback_key]`

## Prompt / 装饰器约束

```python
prompt_restrict(Text2QAQuestionQualityPrompt, Text2QAAnswerAlignmentPrompt, Text2QAAnswerVerifiabilityPrompt, Text2QADownstreamValuePrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
