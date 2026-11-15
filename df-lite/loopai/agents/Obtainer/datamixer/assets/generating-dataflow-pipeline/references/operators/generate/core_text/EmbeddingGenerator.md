# EmbeddingGenerator

[返回领域目录](index.md) · 生成与构造 / 通用文本与 QA / 检索

EmbeddingGenerator算子用于从输入文本生成向量表示（embedding），通常用于语义检索、聚类或下游模型输入等任务。

输入参数：
- embedding_serving：Embedding服务对象，需实现LLMServingABC接口，用于生成文本的向量表示
- input_key：输入文本字段名，默认为'text'
- output_key：输出向量字段名，默认为'embeddings'

输出参数：
- 包含文本向量的DataFrame，每行对应一个输入文本的embedding
- 返回输出字段名（如'embeddings'），可供后续算子引用

## 导入与源码

```python
from dataflow.operators.core_text.generate.embedding_generator import EmbeddingGenerator
```

源码：`dataflow/operators/core_text/generate/embedding_generator.py:9`；SHA-256：`4d6ca8daa6ee68201fa6b12d6aefaad605d0417824ed2ac0dd161d782f051b18`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
EmbeddingGenerator(embedding_serving: LLMServingABC)
run(storage: DataFlowStorage, input_key: str='text', output_key: str='embeddings')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'text'` |
| `output_key` | `'embeddings'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`
