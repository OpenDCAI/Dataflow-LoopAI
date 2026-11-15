# 过滤与选样 / 预训练文本

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [CCNetDeduplicateFilter](CCNetDeduplicateFilter.md) | CCNet去重方法，基于SHA-1哈希算法的前N位进行重复识别，实现精确去重。 |
| [DebertaV3Filter](DebertaV3Filter.md) | 基于DebertaV3Scorer打分器的得分对数据进行过滤。使用Nvidia Deberta V3模型的质量分类器评估文本质量。 |
| [FineWebEduFilter](FineWebEduFilter.md) | 基于FineWebEduScorer打分器的得分对数据进行过滤。Fineweb-Edu是一个用于评估文本教育价值的分类器。 |
| [PairQualFilter](PairQualFilter.md) | 基于PairQualScorer打分器的得分对数据进行过滤。基于BGE模型，使用GPT对文本成对比较打分后训练而成的双语文本质量评分器，得分越高表示质量越高。 |
| [PerplexityFilter](PerplexityFilter.md) | 基于PerplexityScorer打分器的得分对数据进行过滤。基于Huggingface模型计算文本的困惑度，困惑度越低，文本的流畅性和可理解性越高。 |
| [QuratingFilter](QuratingFilter.md) | 基于QuratingScorer打分器的得分对数据进行过滤。通过Qurating模型从四个维度评估文本质量：写作风格、所需专业知识、事实与 trivia 内容、教育价值。 |
| [TextbookFilter](TextbookFilter.md) | 基于TextbookScorer打分器的得分对数据进行过滤。使用FastText分类器评估文本的教育价值，判断文本是否适合作为教材内容。 |

## 相关流水线

按目标选择示例；实例中的参数和提示词服从当前任务约束。

- [text_synthesis_and_quality_pipelines.md](../../../../examples/text_synthesis_and_quality_pipelines.md)
