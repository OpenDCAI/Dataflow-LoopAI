# ChunkedPromptedGenerator

[返回领域目录](index.md) · 生成与构造 / 通用文本与 QA / 检索

基于提示词的生成算子，支持长文本自动分chunk。采用递归二分方式进行chunk切分，确保每段不超过max_chunk_len tokens。从给定的输入文件路径读取内容，生成结果保存至指定输出文件路径。多个生成结果以separator拼接成最终输出字符串。输入参数：
- llm_serving：LLM服务对象，需实现LLMServingABC接口
- system_prompt：系统提示词，定义模型行为，默认为'You are a helpful agent.'
- max_chunk_len：单个chunk的最大token长度，默认为128000
- input_path_key：输入文件路径字段名，默认为'input_path'
- output_path_key：输出文件路径字段名，默认为'output_path'
- json_schema：可选，生成结果的JSON Schema约束
- enc：用于token计算的编码器，需要实现encode方法，默认为tiktoken的cl100k_base编码器，也可以使用HuggingFace 的 AutoTokenizer
- separator：chunk结果拼接分隔符，默认为换行符

## 导入与源码

```python
from dataflow.operators.core_text.generate.chunked_prompted_generator import ChunkedPromptedGenerator
```

源码：`dataflow/operators/core_text/generate/chunked_prompted_generator.py:12`；SHA-256：`d214ef1799864367a473ed59dd9979ddf9da988b3e470771478a08c5f9c24ba0`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
ChunkedPromptedGenerator(llm_serving: LLMServingABC, system_prompt: str='You are a helpful agent.', json_schema: dict=None, max_chunk_len: int=128000, enc=tiktoken.get_encoding('cl100k_base'), separator: str='\n')
run(storage: DataFlowStorage, input_path_key, output_path_key)
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_path_key` | 必填 |
| `output_path_key` | 必填 |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `output_path_key`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`, `tiktoken`。
