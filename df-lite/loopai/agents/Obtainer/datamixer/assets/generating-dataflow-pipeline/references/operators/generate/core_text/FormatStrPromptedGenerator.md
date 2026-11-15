# FormatStrPromptedGenerator

[返回领域目录](index.md) · 生成与构造 / 通用文本与 QA / 检索

基于模板化提示词（Prompt Template）生成内容的算子。该算子使用用户定义的提示模板（StrFormatPrompt 或 DIYPrompt），结合输入数据中的字段自动构造完整提示词并调用大语言模型生成结果。

输入参数：
- llm_serving：LLM服务对象，需实现LLMServingABC接口，用于执行文本生成任务
- prompt_template：提示词模板对象（StrFormatPrompt 或 DIYPromptABC），用于定义提示结构
- input_keys：输入字段映射字典，用于将DataFrame中的列名映射到模板字段
- output_key：输出生成内容字段名，默认为'generated_content'

输出参数：
- 包含生成结果的新DataFrame
- 返回输出字段名，以便后续算子引用

使用场景：
适用于需要通过模板化提示构建多样输入、批量生成文本内容的场景，例如标题生成、摘要生成、问答模板填充等。

## 导入与源码

```python
from dataflow.operators.core_text.generate.format_str_prompted_generator import FormatStrPromptedGenerator
```

源码：`dataflow/operators/core_text/generate/format_str_prompted_generator.py:17`；SHA-256：`cc1a6a1f58059713df7861fbcbed5f1f096171589c7aaaffd9d4786b4dcc84cc`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
FormatStrPromptedGenerator(llm_serving: LLMServingABC, system_prompt: str='You are a helpful agent.', prompt_template: Union[FormatStrPrompt, DIYPromptABC]=FormatStrPrompt, json_schema: dict=None)
run(storage: DataFlowStorage, output_key: str='generated_content', **input_keys: Any)
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `output_key` | `'generated_content'` |

`**input_keys` 是动态参数；按源码中的映射/模板约定传入，不能从静态签名推断列名。

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `output_key`

## Prompt / 装饰器约束

```python
prompt_restrict(FormatStrPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。

## 使用注意

prompt_template 必须实例化 FormatStrPrompt；run 的关键字名对应模板占位符，值对应已有列名。生成最终训练答案时模板只能呈现规范任务，不注入 gold/reference 答案；训练格式按用户目标设置。
