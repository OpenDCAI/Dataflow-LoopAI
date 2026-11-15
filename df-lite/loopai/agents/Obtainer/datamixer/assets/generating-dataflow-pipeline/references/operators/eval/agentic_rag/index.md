# 评估与分类 / 文档证据与多跳 RAG

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [AgenticRAGQAF1SampleEvaluator](AgenticRAGQAF1SampleEvaluator.md) | 该算子用于计算预测答案与参考答案（Ground Truth）之间的 F1 分数。它通过词袋模型（Token-based）评估文本相似度，支持答案归一化及多参考答案匹配。 |

## 相关流水线

按目标选择示例；实例中的参数和提示词服从当前任务约束。

- [agentic_rag_text_pipeline.md](../../../../examples/agentic_rag_text_pipeline.md)
