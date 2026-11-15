# SFTGeneratorSeed

[返回领域目录](index.md) · 生成与构造 / 指令微调数据

基于给定文档内容，生成监督微调格式的问答数据。并支持用户自定义生成内容要求。从原始文档中提取信息，生成符合SFT格式的指令-响应对。输入参数：
- llm_serving：LLM服务对象，需实现LLMServingABC接口
- custom_prompt：用户自定义提示词
- input_key：输入文档内容字段名，默认为'raw_content'
- max_tokens：生成文本的最大token数，默认为4096
输出参数：
- 包含'instruction'、'output'和'raw_content'字段的DataFrame
- 返回包含'instruction'和'output'字段名的列表，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.text_sft.generate.sft_generator_from_seed import SFTGeneratorSeed
```

源码：`dataflow/operators/text_sft/generate/sft_generator_from_seed.py:32`；SHA-256：`b354274a5b5537f01d66653155f34941cc92e4bbc4aa8790bf461c51a6cb4079`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
SFTGeneratorSeed(llm_serving: LLMServingABC, custom_prompt: str)
run(storage: DataFlowStorage, input_key: str='raw_content')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'raw_content'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `None`
- `['instruction', 'output']`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
