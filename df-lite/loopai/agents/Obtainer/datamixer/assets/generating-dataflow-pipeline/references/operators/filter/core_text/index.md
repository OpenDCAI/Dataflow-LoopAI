# 过滤与选样 / 通用文本与 QA / 检索

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [GeneralFilter](GeneralFilter.md) | 该算子支持通过多个自定义函数对 DataFrame 进行灵活过滤。 |
| [KCenterGreedyFilter](KCenterGreedyFilter.md) | 该算子利用 K-Center Greedy 算法从海量文档片段中挑选出具有代表性的样本（Coreset），常用于多样化种子 QA 对的生成。 |
| [PromptedFilter](PromptedFilter.md) | PromptedFilter 使用内置的 PromptedEvaluator 对输入数据进行数值化打分，并根据指定的分数区间（min_score 到 max_score，闭区间）筛选出符合条件的样本。默认情况下打分范围是 1–5，但用户可以通过 system_prompt 自定义其他评分规则。 |

## 相关流水线

按目标选择示例；实例中的参数和提示词服从当前任务约束。

- [basic_generate_and_filter.md](../../../../examples/basic_generate_and_filter.md)
- [multifield_scoring.md](../../../../examples/multifield_scoring.md)
- [multi_stage_pipeline.md](../../../../examples/multi_stage_pipeline.md)
- [text2qa_pipeline.md](../../../../examples/text2qa_pipeline.md)
- [text_benchmark_eval_pipelines.md](../../../../examples/text_benchmark_eval_pipelines.md)
