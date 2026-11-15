# BenchDatasetEvaluatorQuestion

[返回领域目录](index.md) · 评估与分类 / 通用文本与 QA / 检索

该算子用于对比预测答案与标准答案的匹配度，支持两种评估模式：

1. 字符串匹配（match）：使用数学验证方法比较答案，适用于有明确答案的问题
2. 语义匹配（semantic）：使用LLM评估答案的语义相似度，适用于开放性问题

输入参数：
- input_test_answer_key：预测答案字段名
- input_gt_answer_key：标准答案字段名
- input_question_key：问题字段名（语义匹配模式下必需）
- compare_method：比较方法（match/semantic）
- keep_all_samples：参考答案全部为空时是否保留输入行

输出参数：
- answer_match_result：匹配结果（True/False）
- 统计结果将保存到指定的eval_result_path路径

## 导入与源码

```python
from dataflow.operators.core_text.eval.bench_dataset_evaluator_question import BenchDatasetEvaluatorQuestion
```

源码：`dataflow/operators/core_text/eval/bench_dataset_evaluator_question.py:25`；SHA-256：`9167fd338c959efb4c0bac78bf7339069000a6903bb81bf4ba98f56457e839d7`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
BenchDatasetEvaluatorQuestion(eval_result_path: str=None, compare_method: Literal['match', 'semantic']='match', system_prompt: str='You are a helpful assistant specialized in evaluating answer correctness.', llm_serving: LLMServingABC=None, prompt_template: Union[AnswerJudgePromptQuestion, AnswerJudgeMultipleQuestionsPrompt, DIYPromptABC]=AnswerJudgePromptQuestion, support_subquestions: bool=False, keep_all_samples: bool=False)
run(storage: DataFlowStorage, input_test_answer_key: str='generated_cot', input_gt_answer_key: str='golden_answer', input_question_key: str=None) -> list
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_test_answer_key` | `'generated_cot'` |
| `input_gt_answer_key` | `'golden_answer'` |
| `input_question_key` | `None` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `required_columns`
- `self._run_match_evaluation(storage, dataframe, required_columns)`
- `self._run_semantic_evaluation(storage, dataframe, required_columns)`

## Prompt / 装饰器约束

```python
prompt_restrict(AnswerJudgePromptQuestion, AnswerJudgeMultipleQuestionsPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`json5`, `math_verify`, `pandas`。

## 使用注意

同时传规范问题、候选答案和可信 gold；保留原始评审输出及解析结果。
