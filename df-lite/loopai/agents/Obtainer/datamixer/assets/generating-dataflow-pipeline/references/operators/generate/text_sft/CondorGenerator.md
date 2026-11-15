# CondorGenerator

[返回领域目录](index.md) · 生成与构造 / 指令微调数据

基于预置知识树标签，两阶段从0合成SFT格式数据（合成数量大于5000时建议增加标签数量）。第一阶段生成不同难度级别的问题，第二阶段为每个问题生成对应的答案。输入参数：
- llm_serving：LLM服务对象，需实现LLMServingABC接口
- num_samples：生成样本总数，建议小于5000，默认值为15
- prompt_template：提示词模板对象，用于定义提示结构
输出参数：
- 包含'difficulty'、'instruction'和'output'字段的DataFrame
- 返回生成的DataFrame用于后续处理

## 导入与源码

```python
from dataflow.operators.text_sft.generate.condor_generator import CondorGenerator
```

源码：`dataflow/operators/text_sft/generate/condor_generator.py:18`；SHA-256：`69a834b564829925da1b1a38bad8c944d740d81d40e2cf405e4682e3437e025b`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
CondorGenerator(llm_serving: LLMServingABC=None, num_samples=15, use_task_diversity=True, prompt_template: Union[CondorQuestionPrompt, DIYPromptABC]=None)
run(storage: DataFlowStorage, output_instruction_key: str='instruction', output_output_key: str='output', output_difficulty_key: str='difficulty')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `output_instruction_key` | `'instruction'` |
| `output_output_key` | `'output'` |
| `output_difficulty_key` | `'difficulty'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[output_instruction_key, output_output_key, output_difficulty_key]`

## Prompt / 装饰器约束

```python
prompt_restrict(CondorQuestionPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
