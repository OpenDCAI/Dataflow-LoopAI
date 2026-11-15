# ReasoningAnswerGenerator

[返回领域目录](index.md) · 生成与构造 / 数学与通用推理

该算子用于为给定问题生成答案，调用大语言模型进行推理。
输入参数：
- llm_serving：LLM服务实例，用于生成答案
- prompt_template：提示模板对象，用于构建生成提示词
输出参数：
- output_key：生成的答案字段，默认'generated_cot'

## 导入与源码

```python
from dataflow.operators.reasoning.generate.reasoning_answer_generator import ReasoningAnswerGenerator
```

源码：`dataflow/operators/reasoning/generate/reasoning_answer_generator.py:21`；SHA-256：`e89c7ae93d966ba4160fe2c1856e1cdbd022d37a173f5bd277f62fbd977a6df7`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
ReasoningAnswerGenerator(llm_serving: LLMServingABC, prompt_template: Union[MathAnswerGeneratorPrompt, GeneralAnswerGeneratorPrompt, DiyAnswerGeneratorPrompt, DIYPromptABC]=MathAnswerGeneratorPrompt)
run(storage: DataFlowStorage, input_key: str='instruction', output_key: str='generated_cot')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'instruction'` |
| `output_key` | `'generated_cot'` |

## 执行与返回

Runs the answer generation process, reading from the input file and saving results to output.

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[output_key]`

## Prompt / 装饰器约束

```python
prompt_restrict(MathAnswerGeneratorPrompt, GeneralAnswerGeneratorPrompt, DiyAnswerGeneratorPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。

## 使用注意

检查默认 prompt_template 是否注入推理或格式要求；无法仅传规范任务时不能用它生成最终训练 target。
