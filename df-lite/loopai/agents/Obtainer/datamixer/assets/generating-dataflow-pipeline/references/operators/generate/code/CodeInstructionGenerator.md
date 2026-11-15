# CodeInstructionGenerator

[返回领域目录](index.md) · 生成与构造 / 代码

该算子用于生成新的指令,从数据池中随机抽取few-shot样本,生成类似难度的指令。

输入参数:
- input_key: 包含原始指令的字段名 (默认: 'prompt')
输出参数:
- output_key: 用于存储生成指令的字段名 (默认: 'generated_instruction')

## 导入与源码

```python
from dataflow.operators.code.generate.code_gen_instruction import CodeInstructionGenerator
```

源码：`dataflow/operators/code/generate/code_gen_instruction.py:19`；SHA-256：`0e5d0b0815d6de4332ad4ba55d6199e9e49d8ba71700d62eb285c931b30d4aa1`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
CodeInstructionGenerator(llm_serving: LLMServingABC, prompt_template: Union[CodeInstructionGeneratePrompt, DIYPromptABC]=None, num_few_shot: int=3, num_generate: int=10)
run(storage: DataFlowStorage, input_key: str='prompt', output_key: str='generated_instruction') -> List[str]
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'prompt'` |
| `output_key` | `'generated_instruction'` |

## 执行与返回

Executes the instruction synthesis process.
Reads data from the data pool, generates the specified number of new instructions, and saves them to a new DataFrame.

Args:
    storage: DataFlow storage instance
    input_key: Field name containing the original instructions
    output_key: Field name to store generated instructions

Returns:
    A list containing the name of the output column.

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## Prompt / 装饰器约束

```python
prompt_restrict(CodeInstructionGeneratePrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
