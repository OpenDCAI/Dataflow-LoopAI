# KBCChunkGeneratorBatch

[返回领域目录](index.md) · 生成与构造 / 文档解析与知识清洗

原生 knowledge_cleaning generate 算子；行为以实现为准。

## 导入与源码

```python
from dataflow.operators.knowledge_cleaning.generate.kbc_chunk_generator_batch import KBCChunkGeneratorBatch
```

源码：`dataflow/operators/knowledge_cleaning/generate/kbc_chunk_generator_batch.py:20`；SHA-256：`c4967e29e9f7e184145195cfb64b73245d52376767792755b07c769a72184306`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
KBCChunkGeneratorBatch(chunk_size: int=512, chunk_overlap: int=50, split_method: str='token', min_tokens_per_chunk: int=100, tokenizer_name: str='bert-base-uncased')
run(storage: DataFlowStorage, input_key: str='text_path', output_key: str='chunk_path')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'text_path'` |
| `output_key` | `'chunk_path'` |

## 执行与返回

Perform text splitting and save results

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`chonkie`, `pandas`, `tokenizers`, `transformers`。
