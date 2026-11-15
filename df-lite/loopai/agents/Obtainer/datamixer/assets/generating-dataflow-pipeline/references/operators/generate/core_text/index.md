# 生成与构造 / 通用文本与 QA / 检索

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [BenchAnswerGenerator](BenchAnswerGenerator.md) | 该算子用于 bench 评测的统一答案生成，根据 eval_type + keys_map 从 DataFrame 取字段构造 prompt 并批量调用 LLM 生成答案。 |
| [ChunkedPromptedGenerator](ChunkedPromptedGenerator.md) | 基于提示词的生成算子，支持长文本自动分chunk。采用递归二分方式进行chunk切分，确保每段不超过max_chunk_len tokens。从给定的输入文件路径读取内容，生成结果保存至指定输出文件路径。多个生成结果以separator拼接成最终输出字符串。输入参数： |
| [EmbeddingGenerator](EmbeddingGenerator.md) | EmbeddingGenerator算子用于从输入文本生成向量表示（embedding），通常用于语义检索、聚类或下游模型输入等任务。 |
| [FormatStrPromptedGenerator](FormatStrPromptedGenerator.md) | 基于模板化提示词（Prompt Template）生成内容的算子。该算子使用用户定义的提示模板（StrFormatPrompt 或 DIYPrompt），结合输入数据中的字段自动构造完整提示词并调用大语言模型生成结果。 |
| [PromptedGenerator](PromptedGenerator.md) | 基于用户提供的提示词（prompt）生成数据。结合系统提示词和输入内容生成符合要求的输出文本。输入参数： |
| [RandomDomainKnowledgeRowGenerator](RandomDomainKnowledgeRowGenerator.md) | RandomDomainKnowledgeRowGenerator算子用于结合提示模板(prompt_template)与LLM服务对象(llm_serving)，批量生成与指定领域相关的文本内容。 |
| [RetrievalGenerator](RetrievalGenerator.md) | 根据知识库内容和输入文本生成回答。 |
| [Text2MultiHopQAGenerator](Text2MultiHopQAGenerator.md) | A processor for generating multi-hop question-answer pairs from user |
| [Text2QAGenerator](Text2QAGenerator.md) | 该算子用于为给定的文档片段生成种子QA对。 |

## 相关流水线

按目标选择示例；实例中的参数和提示词服从当前任务约束。

- [basic_generate_and_filter.md](../../../../examples/basic_generate_and_filter.md)
- [multifield_scoring.md](../../../../examples/multifield_scoring.md)
- [multi_stage_pipeline.md](../../../../examples/multi_stage_pipeline.md)
- [text2qa_pipeline.md](../../../../examples/text2qa_pipeline.md)
- [text_benchmark_eval_pipelines.md](../../../../examples/text_benchmark_eval_pipelines.md)
