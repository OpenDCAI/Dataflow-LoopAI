# 过滤与选样 / 数学与通用推理

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [ReasoningAnswerFormatterFilter](ReasoningAnswerFormatterFilter.md) | 该算子用于检查答案格式是否符合规范，主要验证数学答案是否包含正确的\boxed{}标记。 |
| [ReasoningAnswerGroundTruthFilter](ReasoningAnswerGroundTruthFilter.md) | 该算子用于对比预测答案与标准答案的匹配度，支持精确匹配和数学验证两种方式。 |
| [ReasoningAnswerModelJudgeFilter](ReasoningAnswerModelJudgeFilter.md) | 该算子用于对答案进行正确性评判，通过比较当前答案与参考答案的语义一致性，判断答案是否正确。调用大语言模型进行语义理解和判断，最终返回每个答案是否正确的二分类结果。 |
| [ReasoningAnswerNgramFilter](ReasoningAnswerNgramFilter.md) | 该算子基于 n-gram 重复率过滤答案，支持中英文： |
| [ReasoningAnswerPipelineRootFilter](ReasoningAnswerPipelineRootFilter.md) | 该算子根据样本是否具有 Ground Truth 添加答案分支标记，并尝试从答案字段中提取缺失的 Ground Truth。 |
| [ReasoningAnswerTokenLengthFilter](ReasoningAnswerTokenLengthFilter.md) | 该算子根据token数量过滤过长的答案。 |
| [ReasoningQuestionFilter](ReasoningQuestionFilter.md) | 该算子用于对问题进行正确性检查，包括格式是否规范、语义是否合理、条件是否矛盾以及是否具备充分信息可解。调用大语言模型依次执行四阶段判断，最终返回每个问题是否合格的二分类结果（保留合格样本）。 |

## 相关流水线

按目标选择示例；实例中的参数和提示词服从当前任务约束。

- [reasoning_math_pipeline.md](../../../../examples/reasoning_math_pipeline.md)
- [reasoning_general_pipeline.md](../../../../examples/reasoning_general_pipeline.md)
- [reasoning_math_fusion_pipeline.md](../../../../examples/reasoning_math_fusion_pipeline.md)
- [reasoning_pretrain_pipeline.md](../../../../examples/reasoning_pretrain_pipeline.md)
- [reasoning_diy_pipeline.md](../../../../examples/reasoning_diy_pipeline.md)
- [reasoning_cpu_clean_pipeline.md](../../../../examples/reasoning_cpu_clean_pipeline.md)
