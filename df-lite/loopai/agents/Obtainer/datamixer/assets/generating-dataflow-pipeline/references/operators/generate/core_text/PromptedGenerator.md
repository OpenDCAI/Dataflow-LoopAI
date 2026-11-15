# PromptedGenerator

[返回领域目录](index.md) · 生成与构造 / 通用文本与 QA / 检索

基于用户提供的提示词（prompt）生成数据。结合系统提示词和输入内容生成符合要求的输出文本。输入参数：
- llm_serving：LLM服务对象，需实现LLMServingABC接口
- system_prompt：系统提示词，定义模型行为，默认为'You are a helpful agent.'
- input_key：输入内容字段名，默认为'raw_content'
- output_key：输出生成内容字段名，默认为'generated_content'
输出参数：
- 包含生成内容的DataFrame
- 返回输出字段名，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.core_text.generate.prompted_generator import PromptedGenerator
```

源码：`dataflow/operators/core_text/generate/prompted_generator.py:11`；SHA-256：`64c9f5ceaf09e37fdca402ee54c7d2d1dbee5b1386c0fb97641e0438a0ab735a`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
PromptedGenerator(llm_serving: LLMServingABC, system_prompt: str='You are a helpful agent.', user_prompt: str='', json_schema: dict=None)
run(storage: DataFlowStorage, input_key: str='raw_content', output_key: str='generated_content')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'raw_content'` |
| `output_key` | `'generated_content'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `None`
- `output_key`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。

## 使用注意

最终训练答案使用空 system_prompt、空 user_prompt、json_schema=None，只传规范任务。源码跳过假值输入但整列赋值，混入空值可能造成长度不匹配，先过滤空输入。
