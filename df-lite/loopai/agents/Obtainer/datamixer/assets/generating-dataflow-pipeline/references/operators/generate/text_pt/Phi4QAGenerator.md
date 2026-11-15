# Phi4QAGenerator

[返回领域目录](index.md) · 生成与构造 / 预训练文本

基于给定文档内容，生成预训练格式的多轮对话问答数据。将原始文档内容转换为适合语言模型预训练的对话格式数据。输入参数：
- llm_serving：LLM服务对象，需实现LLMServingABC接口
- input_key：输入文档内容字段名，默认为'raw_content'
- output_key：输出生成内容字段名，默认为'generated_content'
输出参数：
- 包含原始内容和生成内容的DataFrame
- 返回输出字段名，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.text_pt.generate.phi4qa_generator import Phi4QAGenerator
```

源码：`dataflow/operators/text_pt/generate/phi4qa_generator.py:16`；SHA-256：`e0fe88811c7c6ca95ce132823e49791d64655845a5997e8ab86d86180aeeff7e`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
Phi4QAGenerator(llm_serving: LLMServingABC)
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

## Prompt / 装饰器约束

```python
prompt_restrict(Phi4QAGeneratorPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
