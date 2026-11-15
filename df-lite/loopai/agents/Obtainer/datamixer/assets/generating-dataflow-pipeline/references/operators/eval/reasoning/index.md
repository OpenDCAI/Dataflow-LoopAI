# 评估与分类 / 数学与通用推理

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [ReasoningCategoryDatasetEvaluator](ReasoningCategoryDatasetEvaluator.md) | 该算子用于统计数据集中的类别信息，包括主类别和次类别的分布情况。它计算每个类别的样本数量，并返回类别分布的统计结果。 |
| [ReasoningDifficultyDatasetEvaluator](ReasoningDifficultyDatasetEvaluator.md) | 该算子用于统计数据集中的难度信息，计算不同难度级别的样本数量分布。它统计每个难度级别的样本数量，并返回难度分布的统计结果。 |
| [ReasoningQuestionCategorySampleEvaluator](ReasoningQuestionCategorySampleEvaluator.md) | 该算子用于对用户问题进行多级分类（主分类和子分类）。通过大语言模型对输入问题进行语义分析，输出分类编码结果。 |
| [ReasoningQuestionDifficultySampleEvaluator](ReasoningQuestionDifficultySampleEvaluator.md) | 该算子用于评估问题的难度等级。通过大语言模型分析问题复杂度，输出1-10级的难度评分。 |
| [ReasoningQuestionSolvableSampleEvaluator](ReasoningQuestionSolvableSampleEvaluator.md) | 该算子用于对用户问题进行多级分类（主分类和子分类）。通过大语言模型对输入问题进行语义分析，输出分类编码结果。 |
| [ReasoningTokenDatasetEvaluator](ReasoningTokenDatasetEvaluator.md) | 该算子用于统计数据集中问题和回答的token信息，包括token数量的最小值、最大值、平均值和中位数等统计指标。它使用指定的tokenizer对文本进行编码，并计算token长度的分布情况。 |

## 相关流水线

按目标选择示例；实例中的参数和提示词服从当前任务约束。

- [reasoning_math_pipeline.md](../../../../examples/reasoning_math_pipeline.md)
- [reasoning_general_pipeline.md](../../../../examples/reasoning_general_pipeline.md)
- [reasoning_math_fusion_pipeline.md](../../../../examples/reasoning_math_fusion_pipeline.md)
- [reasoning_pretrain_pipeline.md](../../../../examples/reasoning_pretrain_pipeline.md)
- [reasoning_diy_pipeline.md](../../../../examples/reasoning_diy_pipeline.md)
- [reasoning_cpu_clean_pipeline.md](../../../../examples/reasoning_cpu_clean_pipeline.md)
