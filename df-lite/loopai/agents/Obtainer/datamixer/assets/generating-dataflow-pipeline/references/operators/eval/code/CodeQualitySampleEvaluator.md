# CodeQualitySampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 代码

该算子用于评估生成的代码片段与其源指令的匹配质量，并输出分数和反馈。

输入参数：
- input_instruction_key: 包含人类指令的字段名 (默认: 'generated_instruction')
- input_code_key: 包含生成代码的字段名 (默认: 'generated_code')
输出参数：
- output_score_key: 用于存储质量分数的字段名 (默认: 'quality_score')
- output_feedback_key: 用于存储质量反馈的字段名 (默认: 'quality_feedback')

## 导入与源码

```python
from dataflow.operators.code.eval.code_quality_sample_evaluator import CodeQualitySampleEvaluator
```

源码：`dataflow/operators/code/eval/code_quality_sample_evaluator.py:20`；SHA-256：`9c9e9ad3096438273ea59f5fe2ac963d1235dea193fdc02c04ec61fb14b722fc`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
CodeQualitySampleEvaluator(llm_serving: LLMServingABC, prompt_template: Union[CodeQualityEvaluatorPrompt, DiyCodePrompt, DIYPromptABC]=None)
run(storage: DataFlowStorage, input_instruction_key: str, input_code_key: str, output_score_key: str='quality_score', output_feedback_key: str='quality_feedback')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_instruction_key` | 必填 |
| `input_code_key` | 必填 |
| `output_score_key` | `'quality_score'` |
| `output_feedback_key` | `'quality_feedback'` |

## 执行与返回

Executes the scoring process for instruction-code pairs.

Args:
    storage: Data storage object
    input_key: Field name containing instruction-code pairs
    output_score_key: Field name for quality scores
    output_feedback_key: Field name for quality feedback

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## Prompt / 装饰器约束

```python
prompt_restrict(CodeQualityEvaluatorPrompt, DiyCodePrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
