# 生成与构造 / 文档证据与多跳 RAG

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [AgenticRAGAtomicTaskGenerator](AgenticRAGAtomicTaskGenerator.md) | 该算子用于为提供的文本内容生成合适的高质量问题与可验证答案。 |
| [AgenticRAGDepthQAGenerator](AgenticRAGDepthQAGenerator.md) | 该算子以已有问答生成更深度的问题。 |
| [AgenticRAGWidthQAGenerator](AgenticRAGWidthQAGenerator.md) | 该算子用于结合两个问答，生成新的问题。 |

## 相关流水线

按目标选择示例；实例中的参数和提示词服从当前任务约束。

- [agentic_rag_text_pipeline.md](../../../../examples/agentic_rag_text_pipeline.md)
