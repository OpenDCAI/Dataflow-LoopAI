# ReasoningAnswerModelJudgeFilter

[返回领域目录](index.md) · 过滤与选样 / 数学与通用推理

该算子用于对答案进行正确性评判，通过比较当前答案与参考答案的语义一致性，判断答案是否正确。调用大语言模型进行语义理解和判断，最终返回每个答案是否正确的二分类结果。
输入参数：
- system_prompt：系统提示词，用于定义模型行为
- llm_serving：LLM服务对象，需实现LLMServingABC接口
- prompt_template：提示模板对象，用于构建评判提示词
- keep_all_samples：是否保留所有样本，默认为False（仅保留正确答案）
- question_key：问题字段名，默认为'question'
- answer_key：当前答案字段名，默认为'answer'
- reference_key：参考答案字段名，默认为'reference_answer'
输出参数：
- DataFrame，包含原始数据和判断结果（answer_match_result字段）
- 如果keep_all_samples为False，则仅保留判断结果为True的行
- 返回包含输入字段名的列表，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.reasoning.filter.reasoning_answer_model_judge_filter import ReasoningAnswerModelJudgeFilter
```

源码：`dataflow/operators/reasoning/filter/reasoning_answer_model_judge_filter.py:20`；SHA-256：`fabe188079547b058f073ebf2fa4a313983d21dfb920c453d0cec6b23cf172b1`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
ReasoningAnswerModelJudgeFilter(system_prompt: str='You are a helpful assistant specialized in evaluating answer correctness.', llm_serving: LLMServingABC=None, prompt_template: Union[AnswerJudgePromptQuestion, AnswerJudgePrompt, DIYPromptABC]=AnswerJudgePromptQuestion, keep_all_samples: bool=False)
run(storage: DataFlowStorage, input_question_key: str='question', input_answer_key: str='answer', input_reference_key: str='reference_answer') -> list
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_question_key` | `'question'` |
| `input_answer_key` | `'answer'` |
| `input_reference_key` | `'reference_answer'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `required_columns`
- `required_columns + ['answer_match_result']`

## Prompt / 装饰器约束

```python
prompt_restrict(AnswerJudgePromptQuestion, AnswerJudgePrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`, `pandas`。
