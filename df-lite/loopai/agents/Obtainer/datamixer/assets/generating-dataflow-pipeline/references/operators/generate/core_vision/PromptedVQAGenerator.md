# PromptedVQAGenerator

[返回领域目录](index.md) · 生成与构造 / 视觉

该算子用于视觉问答生成，接收包含图像和问题的输入内容，使用大语言模型生成回答，并将生成的回答保存到数据框中。
输入参数：
- llm_serving：LLM服务对象，需实现LLMServingABC接口
- system_prompt：系统提示词，用于定义模型行为，默认为'You are a helpful assistant.'
- input_key：输入内容的字段名，默认为'raw_content'
- output_key：输出生成内容的字段名，默认为'generated_content'
输出参数：
- 返回输出字段名，用于后续算子引用
- 在数据框中添加包含生成回答的新列

## 导入与源码

```python
from dataflow.operators.core_vision.generate.prompted_vqa_generator import PromptedVQAGenerator
```

源码：`dataflow/operators/core_vision/generate/prompted_vqa_generator.py:9`；SHA-256：`3457cb80603528527f8d85cfb902d263e1e478f7b4dc4c5462a6ab9cdd32213d`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
PromptedVQAGenerator(llm_serving: LLMServingABC, system_prompt: str='You are a helpful assistant.')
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

- `output_key`
