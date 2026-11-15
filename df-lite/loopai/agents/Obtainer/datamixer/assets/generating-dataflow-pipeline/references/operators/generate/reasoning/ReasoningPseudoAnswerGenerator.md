# ReasoningPseudoAnswerGenerator

[返回领域目录](index.md) · 生成与构造 / 数学与通用推理

该算子生成多个候选答案并通过统计选择最优解，实现伪答案生成。

输入参数：
- input_file：输入文件路径
- output_file：输出文件路径
- max_times：最大生成次数
- selection_mode：统计选择模式（frequency/consistency）

输出参数：
- final_answer：最终选择答案字段
- candidate_answers：候选答案列表字段

## 导入与源码

```python
from dataflow.operators.reasoning.generate.reasoning_pseudo_answer_generator import ReasoningPseudoAnswerGenerator
```

源码：`dataflow/operators/reasoning/generate/reasoning_pseudo_answer_generator.py:18`；SHA-256：`13e1171cf46bd69056404a7f447aed53bb46e82148423060cd4568d56772f689`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
ReasoningPseudoAnswerGenerator(llm_serving: LLMServingABC=None, max_times: int=3)
run(storage: DataFlowStorage, input_key: str='instruction', output_key_answer: str='pseudo_answers', output_key_answer_value: str='pseudo_answer_value', output_key_solutions: str='pseudo_solutions', output_key_correct_solution_example: str='pseudo_correct_solution_example')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'instruction'` |
| `output_key_answer` | `'pseudo_answers'` |
| `output_key_answer_value` | `'pseudo_answer_value'` |
| `output_key_solutions` | `'pseudo_solutions'` |
| `output_key_correct_solution_example` | `'pseudo_correct_solution_example'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[output_key_answer, output_key_answer_value, output_key_solutions, output_key_correct_solution_example]`

## Prompt / 装饰器约束

```python
prompt_restrict(MathAnswerGeneratorPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
