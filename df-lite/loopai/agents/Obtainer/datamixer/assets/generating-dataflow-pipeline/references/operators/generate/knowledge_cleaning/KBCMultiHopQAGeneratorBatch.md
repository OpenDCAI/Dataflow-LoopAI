# KBCMultiHopQAGeneratorBatch

[返回领域目录](index.md) · 生成与构造 / 文档解析与知识清洗

A processor for generating multi-hop question-answer pairs from user
data.

This class handles the processing of text data to generate multi-hop
question-answer pairs using either an AI model or rule-based approaches.
It manages the entire pipeline from text preprocessing to dataset curation.

## 导入与源码

```python
from dataflow.operators.knowledge_cleaning.generate.kbc_multihop_qa_generator_batch import KBCMultiHopQAGeneratorBatch
```

源码：`dataflow/operators/knowledge_cleaning/generate/kbc_multihop_qa_generator_batch.py:22`；SHA-256：`2653918439d7ec55ed1082abef49ad7d253b15b4330d4fac5e85f0c82b4fda6d`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
KBCMultiHopQAGeneratorBatch(llm_serving: LLMServingABC, seed: int=0, lang='en', prompt_template: Union[Text2MultiHopQAGeneratorPrompt, DIYPromptABC]=None)
run(storage: DataFlowStorage=None, input_key: str='chunk_path', output_key: str='enhanced_chunk_path')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'chunk_path'` |
| `output_key` | `'enhanced_chunk_path'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[output_key]`

## Prompt / 装饰器约束

```python
prompt_restrict(Text2MultiHopQAGeneratorPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`, `tqdm`。
