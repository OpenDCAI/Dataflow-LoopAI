# 评估与分类 / 通用文本与 QA / 检索

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [BenchDatasetEvaluator](BenchDatasetEvaluator.md) | 该算子用于对比预测答案与标准答案的匹配度，支持两种评估模式： |
| [BenchDatasetEvaluatorQuestion](BenchDatasetEvaluatorQuestion.md) | 该算子用于对比预测答案与标准答案的匹配度，支持两种评估模式： |
| [PromptedEvaluator](PromptedEvaluator.md) | PromptedEvaluator：使用 LLM 根据系统提示词对数据质量进行评分，并将评分写回 DataFrame（同时通过 storage 持久化）。模型应只输出分数（整数）。 |
| [Text2QASampleEvaluator](Text2QASampleEvaluator.md) | 该算子用于为给的的文档片段生成种子QA对打分 |
| [UnifiedBenchDatasetEvaluator](UnifiedBenchDatasetEvaluator.md) | 该算子用于统一 Bench 评测，支持多种任务范式并将评测结果写回 DataFrame，同时输出整体统计到 eval_result_path。 |

## 相关流水线

按目标选择示例；实例中的参数和提示词服从当前任务约束。

- [basic_generate_and_filter.md](../../../../examples/basic_generate_and_filter.md)
- [multifield_scoring.md](../../../../examples/multifield_scoring.md)
- [multi_stage_pipeline.md](../../../../examples/multi_stage_pipeline.md)
- [text2qa_pipeline.md](../../../../examples/text2qa_pipeline.md)
- [text_benchmark_eval_pipelines.md](../../../../examples/text_benchmark_eval_pipelines.md)
