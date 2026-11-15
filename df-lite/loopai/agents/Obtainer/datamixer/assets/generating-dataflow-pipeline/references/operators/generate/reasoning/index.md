# 生成与构造 / 数学与通用推理

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [ReasoningAnswerExtractionQwenMathEvalGenerator](ReasoningAnswerExtractionQwenMathEvalGenerator.md) | 该算子用于从数学问题回答中提取规范化答案表达式，进行字符串清洗、单位处理和格式标准化。 |
| [ReasoningAnswerGenerator](ReasoningAnswerGenerator.md) | 该算子用于为给定问题生成答案，调用大语言模型进行推理。 |
| [ReasoningPretrainFormatConvertGenerator](ReasoningPretrainFormatConvertGenerator.md) | 该算子用于将SFT格式数据转换为预训练格式。 |
| [ReasoningPseudoAnswerGenerator](ReasoningPseudoAnswerGenerator.md) | 该算子生成多个候选答案并通过统计选择最优解，实现伪答案生成。 |
| [ReasoningQuestionFusionGenerator](ReasoningQuestionFusionGenerator.md) | 该算子用于基于现有问题生成新问题。 |
| [ReasoningQuestionGenerator](ReasoningQuestionGenerator.md) | 该算子用于基于现有问题生成新问题。 |

## 相关流水线

按目标选择示例；实例中的参数和提示词服从当前任务约束。

- [reasoning_math_pipeline.md](../../../../examples/reasoning_math_pipeline.md)
- [reasoning_general_pipeline.md](../../../../examples/reasoning_general_pipeline.md)
- [reasoning_math_fusion_pipeline.md](../../../../examples/reasoning_math_fusion_pipeline.md)
- [reasoning_pretrain_pipeline.md](../../../../examples/reasoning_pretrain_pipeline.md)
- [reasoning_diy_pipeline.md](../../../../examples/reasoning_diy_pipeline.md)
- [reasoning_cpu_clean_pipeline.md](../../../../examples/reasoning_cpu_clean_pipeline.md)
