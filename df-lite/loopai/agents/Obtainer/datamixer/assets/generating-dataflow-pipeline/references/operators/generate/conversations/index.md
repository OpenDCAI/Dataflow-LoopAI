# 生成与构造 / 对话与函数调用

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [AtomTaskGenerator](AtomTaskGenerator.md) | 根据输入的场景信息，使用LLM服务生成对应的原子任务。 |
| [ConsistentChatGenerator](ConsistentChatGenerator.md) | 根据预置主题和人类意图，两阶段从0合成多轮对话格式数据（合成数量大于9000时建议增加标签数量）。 |
| [FunctionGenerator](FunctionGenerator.md) | 基于组合任务及其相关子任务，使用LLM服务生成对应的函数列表。输入参数： |
| [MultiTurnConversationGenerator](MultiTurnConversationGenerator.md) | 根据组合任务及其子任务函数，使用LLM服务模拟多轮对话过程，由User、Assistant和Tool三个Agent协同生成完整的对话数据。 |
| [ParaSeqTaskGenerator](ParaSeqTaskGenerator.md) | 基于原子任务，使用LLM服务生成三个任务类型：并行任务、后继任务以及这三者的组合任务。 |
| [ScenarioExpandGenerator](ScenarioExpandGenerator.md) | 基于原始场景生成新的替代场景，使用LLM服务重写或改写原有场景内容。 |
| [ScenarioExtractGenerator](ScenarioExtractGenerator.md) | 从对话内容中提取场景信息，使用LLM服务分析对话并生成场景描述。 |
| [SequentialTaskGenerator](SequentialTaskGenerator.md) | 根据输入的原子任务，使用LLM服务生成该任务的后继任务和两者的组合任务。 |

## 相关流水线

按目标选择示例；实例中的参数和提示词服从当前任务约束。

- [function_call_text_pipeline.md](../../../../examples/function_call_text_pipeline.md)
- [text_synthesis_and_quality_pipelines.md](../../../../examples/text_synthesis_and_quality_pipelines.md)
