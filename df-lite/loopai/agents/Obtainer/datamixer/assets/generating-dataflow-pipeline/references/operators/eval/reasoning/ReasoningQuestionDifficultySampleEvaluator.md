# ReasoningQuestionDifficultySampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 数学与通用推理

该算子用于评估问题的难度等级。通过大语言模型分析问题复杂度，输出1-10级的难度评分。

输入参数：
- eval_stage：评估阶段标识
- read_min/max_score：分数过滤阈值
- 其他参数同ReasoningCategoryDatasetEvaluator

输出参数：
- difficulty_score：数值型难度评分（1-10）

## 导入与源码

```python
from dataflow.operators.reasoning.eval.reasoning_question_difficulty_sample_evaluator import ReasoningQuestionDifficultySampleEvaluator
```

源码：`dataflow/operators/reasoning/eval/reasoning_question_difficulty_sample_evaluator.py:17`；SHA-256：`5e592d865ba9a274c09cf26e0edc2d17f750dff795a607bb64aa15b4470318ca`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
ReasoningQuestionDifficultySampleEvaluator(llm_serving: LLMServingABC=None)
run(storage: DataFlowStorage, input_key: str, output_key: str='difficulty_score') -> None
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'difficulty_score'` |

## 执行与返回

Run the question difficulty classification process.

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[output_key]`

## Prompt / 装饰器约束

```python
prompt_restrict(MathQuestionDifficultyPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
