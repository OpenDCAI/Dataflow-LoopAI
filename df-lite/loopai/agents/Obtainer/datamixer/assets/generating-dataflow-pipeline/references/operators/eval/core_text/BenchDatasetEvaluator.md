# BenchDatasetEvaluator

[返回领域目录](index.md) · 评估与分类 / 通用文本与 QA / 检索

该算子用于对比预测答案与标准答案的匹配度，支持两种评估模式：

1. 字符串匹配（match）：使用数学验证方法比较答案，适用于有明确答案的问题
2. 语义匹配（semantic）：使用LLM评估语义相似度，仅输入预测答案与标准答案

输入参数：
- input_test_answer_key：预测答案字段名
- input_gt_answer_key：标准答案字段名
- compare_method：比较方法（match/semantic）

输出参数：
- answer_match_result：匹配结果（True/False）
- 统计结果将保存到指定的eval_result_path路径

## 导入与源码

```python
from dataflow.operators.core_text.eval.bench_dataset_evaluator import BenchDatasetEvaluator
```

源码：`dataflow/operators/core_text/eval/bench_dataset_evaluator.py:24`；SHA-256：`343fe375fe8cfc47cf3aedd34b12e0860600e3d0d0d8924375a4e5d7db89ae7a`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
BenchDatasetEvaluator(eval_result_path: str=None, compare_method: Literal['match', 'semantic']='match', system_prompt: str='You are a helpful assistant specialized in evaluating answer correctness.', llm_serving: LLMServingABC=None, prompt_template: Union[AnswerJudgePrompt, DIYPromptABC]=AnswerJudgePrompt)
run(storage: DataFlowStorage, input_test_answer_key: str='generated_cot', input_gt_answer_key: str='golden_answer') -> list
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_test_answer_key` | `'generated_cot'` |
| `input_gt_answer_key` | `'golden_answer'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[input_test_answer_key, input_gt_answer_key]`
- `[input_test_answer_key, input_gt_answer_key, 'answer_match_result']`

## Prompt / 装饰器约束

```python
prompt_restrict(AnswerJudgePrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`math_verify`, `numpy`, `pandas`。

## 使用注意

语义正确性评估必须包含问题上下文；该算子不支持时改用 BenchDatasetEvaluatorQuestion。
