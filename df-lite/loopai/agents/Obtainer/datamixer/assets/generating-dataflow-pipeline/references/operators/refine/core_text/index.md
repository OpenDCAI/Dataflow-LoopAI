# 清洗与改写 / 通用文本与 QA / 检索

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [PandasOperator](PandasOperator.md) | 该算子支持通过多个自定义函数对 DataFrame 进行任意操作（如添加列、重命名、排序等）。 |
| [PromptedRefiner](PromptedRefiner.md) | PromptedRefiner 根据给定的 system_prompt 对指定列的文本进行改写/润色/规范化，并将结果**就地写回**同一列（覆盖原内容）。其做法是对每一行拼接 `system_prompt + raw_content` 作为模型输入，批量生成改写结果。 |

## 相关流水线

按目标选择示例；实例中的参数和提示词服从当前任务约束。

- [basic_generate_and_filter.md](../../../../examples/basic_generate_and_filter.md)
- [multifield_scoring.md](../../../../examples/multifield_scoring.md)
- [multi_stage_pipeline.md](../../../../examples/multi_stage_pipeline.md)
- [text2qa_pipeline.md](../../../../examples/text2qa_pipeline.md)
- [text_benchmark_eval_pipelines.md](../../../../examples/text_benchmark_eval_pipelines.md)
