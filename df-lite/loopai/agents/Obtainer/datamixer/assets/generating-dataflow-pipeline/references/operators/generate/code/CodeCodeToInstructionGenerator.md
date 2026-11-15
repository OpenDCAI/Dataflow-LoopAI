# CodeCodeToInstructionGenerator

[返回领域目录](index.md) · 生成与构造 / 代码

该算子用于分析代码片段并反向生成可能产生该代码的人类指令。

输入参数：
- input_key: 包含原始代码片段的字段名 (默认: 'code')
输出参数：
- output_key: 用于存储生成指令的字段名 (默认: 'generated_instruction')

## 导入与源码

```python
from dataflow.operators.code.generate.code_code_to_instruction_generator import CodeCodeToInstructionGenerator
```

源码：`dataflow/operators/code/generate/code_code_to_instruction_generator.py:19`；SHA-256：`0e8928719181e4bf504f35c4054764f89fcdcd06804d7856842110ecbde889d4`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
CodeCodeToInstructionGenerator(llm_serving: LLMServingABC, prompt_template: Union[CodeCodeToInstructionGeneratorPrompt, DiyCodePrompt, DIYPromptABC]=None)
run(storage: DataFlowStorage, input_key: str='code', output_key: str='generated_instruction') -> List[str]
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'code'` |
| `output_key` | `'generated_instruction'` |

## 执行与返回

Executes the instruction synthesis process.

It reads data from storage, generates instructions for each code snippet,
and writes the updated data back to storage.

Returns:
    A list containing the name of the newly created output column.

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## Prompt / 装饰器约束

```python
prompt_restrict(CodeCodeToInstructionGeneratorPrompt, DiyCodePrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
