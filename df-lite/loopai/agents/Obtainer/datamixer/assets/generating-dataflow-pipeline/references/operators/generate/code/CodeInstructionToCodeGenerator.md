# CodeInstructionToCodeGenerator

[返回领域目录](index.md) · 生成与构造 / 代码

该算子根据给定的人类指令生成相应的代码片段。

输入参数：
- input_key: 包含人类指令的字段名 (默认: 'instruction')
输出参数：
- output_key: 用于存储生成代码的字段名 (默认: 'generated_code')

## 导入与源码

```python
from dataflow.operators.code.generate.code_instruction_to_code_generator import CodeInstructionToCodeGenerator
```

源码：`dataflow/operators/code/generate/code_instruction_to_code_generator.py:20`；SHA-256：`1aad4843287fe51c43987338f8293e4e09bac6897189b7053f80dd8c54646356`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
CodeInstructionToCodeGenerator(llm_serving: LLMServingABC, prompt_template: Union[CodeInstructionToCodeGeneratorPrompt, DiyCodePrompt, DIYPromptABC]=None)
run(storage: DataFlowStorage, input_key: str='instruction', output_key: str='generated_code') -> List[str]
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'instruction'` |
| `output_key` | `'generated_code'` |

## 执行与返回

Executes the code generation process.

It reads data from storage, generates code for each instruction,
and writes the updated data back to storage.

Returns:
    A list containing the name of the newly created output column.

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## Prompt / 装饰器约束

```python
prompt_restrict(CodeInstructionToCodeGeneratorPrompt, DiyCodePrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
