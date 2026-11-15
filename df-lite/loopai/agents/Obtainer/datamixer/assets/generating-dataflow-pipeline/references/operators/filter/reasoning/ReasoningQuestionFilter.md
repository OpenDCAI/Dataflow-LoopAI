# ReasoningQuestionFilter

[返回领域目录](index.md) · 过滤与选样 / 数学与通用推理

该算子用于对问题进行正确性检查，包括格式是否规范、语义是否合理、条件是否矛盾以及是否具备充分信息可解。调用大语言模型依次执行四阶段判断，最终返回每个问题是否合格的二分类结果（保留合格样本）。
输入参数：
- system_prompt：系统提示词，用于定义模型行为
- llm_serving：LLM服务对象，需实现LLMServingABC接口
- prompt_template：提示模板对象，用于构建检查提示词
- input_key：输入问题字段名，默认为'math_problem'
输出参数：
- 过滤后的DataFrame，仅保留判断结果为True的行
- 返回包含输入字段名的列表，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.reasoning.filter.reasoning_question_filter import ReasoningQuestionFilter
```

源码：`dataflow/operators/reasoning/filter/reasoning_question_filter.py:21`；SHA-256：`4055852cf63ac537427517e5a796111028824c366a69bded42e0e25fa9a47260`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
ReasoningQuestionFilter(system_prompt: str='You are a helpful assistant.', llm_serving: LLMServingABC=None, prompt_template: Union[MathQuestionFilterPrompt, GeneralQuestionFilterPrompt, DiyQuestionFilterPrompt, DIYPromptABC]=MathQuestionFilterPrompt)
run(storage: DataFlowStorage, input_key: str='math_problem') -> list
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'math_problem'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[input_key]`

## Prompt / 装饰器约束

```python
prompt_restrict(MathQuestionFilterPrompt, GeneralQuestionFilterPrompt, DiyQuestionFilterPrompt)
```
