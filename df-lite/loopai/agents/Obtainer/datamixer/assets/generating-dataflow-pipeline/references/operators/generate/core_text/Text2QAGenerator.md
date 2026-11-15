# Text2QAGenerator

[返回领域目录](index.md) · 生成与构造 / 通用文本与 QA / 检索

该算子用于为给定的文档片段生成种子QA对。

输入参数：
- input_key: 包含文档片段的字段名
- prompt_key: 包含提示词的字段名
- output_question_key: 包含生成问题的字段名
- output_answer_key: 包含生成答案的字段名

## 导入与源码

```python
from dataflow.operators.core_text.generate.text2qa_generator import Text2QAGenerator
```

源码：`dataflow/operators/core_text/generate/text2qa_generator.py:19`；SHA-256：`a778341d5e19eb4edf96aa42372dc3bbf83e2203157512084abe434355f65b4e`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
Text2QAGenerator(llm_serving: LLMServingABC)
run(storage: DataFlowStorage, input_key: str='text', input_question_num: int=1, output_prompt_key: str='generated_prompt', output_question_key: str='generated_question', output_answer_key: str='generated_answer')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'text'` |
| `output_prompt_key` | `'generated_prompt'` |
| `output_question_key` | `'generated_question'` |
| `output_answer_key` | `'generated_answer'` |

## 执行与返回

Runs the QA generation process, reading from the input file and saving results to output.

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_question_key, self.output_answer_key]`

## Prompt / 装饰器约束

```python
prompt_restrict(Text2QAAutoPromptGeneratorPrompt, Text2QASeedQuestionGeneratorPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
