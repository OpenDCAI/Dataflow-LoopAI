# ReasoningQuestionFusionGenerator

[返回领域目录](index.md) · 生成与构造 / 数学与通用推理

该算子用于基于现有问题生成新问题。
输入参数：
- num_prompts：生成问题的数量，整数，范围1-5（含），默认1
- llm_serving：LLM服务实例，用于生成问题
- prompt_template：提示模板对象，用于构建生成提示词
输出参数：
- 原始输入列（由input_key指定）：新增生成的问题
- Synth_or_Input：标识问题来源，'input'表示原始问题，'synth'表示生成的新问题

## 导入与源码

```python
from dataflow.operators.reasoning.generate.reasoning_question_fusion_generator import ReasoningQuestionFusionGenerator
```

源码：`dataflow/operators/reasoning/generate/reasoning_question_fusion_generator.py:20`；SHA-256：`d9e767c671682e1cf38169e84652e6cd1c19c1af4678a4a83b788b5417e0e82a`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
ReasoningQuestionFusionGenerator(num_prompts: int=1, llm_serving: LLMServingABC=None, prompt_template: Union[MathQuestionParallelFusionGeneratorPrompt, MathQuestionSequentialFusionGeneratorPrompt, MathQuestionConditionFusionGeneratorPrompt, DIYPromptABC]=None)
run(storage: DataFlowStorage, input_problem_1: str, input_problem_2: str, output_key: str)
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `output_key` | 必填 |

## 执行与返回

Run the question generation process.

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## Prompt / 装饰器约束

```python
prompt_restrict(MathQuestionParallelFusionGeneratorPrompt, MathQuestionSequentialFusionGeneratorPrompt, MathQuestionConditionFusionGeneratorPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
