# 评估与分类 / 预训练文本

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [DebertaV3SampleEvaluator](DebertaV3SampleEvaluator.md) | 基于Nvidia Deberta V3模型的质量分类器，用于评估文本质量并返回分类结果。 |
| [FineWebEduSampleEvaluator](FineWebEduSampleEvaluator.md) | 基于Fineweb-Edu分类器评估文本的教育价值。该分类器使用预训练的序列分类模型对文本进行评估，返回0-1之间的分数，分数越高表示文本的教育价值越高。适用于筛选具有教育意义的文本内容。 |
| [MetaSampleEvaluator](MetaSampleEvaluator.md) | 通过LLM评估文本的多个元属性，包括文本结构、多样性与复杂性、流畅性与可理解性、安全性、教育价值以及内容准确性与有效性。 |
| [PairQualSampleEvaluator](PairQualSampleEvaluator.md) | 基于BGE模型和GPT成对比较数据训练的文本质量评分器，支持中英文输入。通过对文本进行单样本评估，返回0-1之间的质量分数，分数越高表示文本质量越好。模型分为英文版本(zks2856/PairQual-Scorer-en)和中文版本(zks2856/PairQual-Scorer-zh)。 |
| [PerplexitySampleEvaluator](PerplexitySampleEvaluator.md) | 基于Huggingface语言模型计算文本的困惑度(Perplexity)，困惑度越低表示文本的流畅性和可理解性越高。输入参数： |
| [QuratingSampleEvaluator](QuratingSampleEvaluator.md) | 通过Qurating模型(princeton-nlp/QuRater-1.3B)从四个维度评估文本质量：写作风格(writing_style)、所需专业程度(required_expertise)、事实与趣闻(facts_and_trivia)和教育价值(educational_value)。每个维度返回0-1之间的分数，综合评估文本的整体质量。 |
| [TextbookSampleEvaluator](TextbookSampleEvaluator.md) | 基于FastText分类器(kenhktsui/llm-data-textbook-quality-fasttext-classifer-v2)评估文本的教育价值，将文本分为低(Low)、中(Mid)、高(High)三个等级，并映射为1.0、3.0、5.0的分数。适用于筛选适合作为教材的高质量文本内容。 |

## 相关流水线

按目标选择示例；实例中的参数和提示词服从当前任务约束。

- [text_synthesis_and_quality_pipelines.md](../../../../examples/text_synthesis_and_quality_pipelines.md)
