# 评估与分类 / 通用文本质量与清洗

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [BertSampleEvaluator](BertSampleEvaluator.md) | 使用BERTScore评估生成文本与参考文本的相似度，基于上下文嵌入计算P/R/F1分数。 |
| [BleuSampleEvaluator](BleuSampleEvaluator.md) | 计算BLEU分数评估生成文本与参考文本的n-gram重叠度，支持1-4元语法分析。 |
| [CiderSampleEvaluator](CiderSampleEvaluator.md) | 使用CIDEr指标评估生成文本与参考文本的相似度，基于TF-IDF加权的n-gram重叠度。 |
| [LangkitSampleEvaluator](LangkitSampleEvaluator.md) | 使用Langkit工具包计算文本统计信息，帮助评估文本结构复杂性和可读性。提取多种语言特征，包括句子长度、词汇多样性、情感倾向等。 |
| [LexicalDiversitySampleEvaluator](LexicalDiversitySampleEvaluator.md) | 使用MTLD（词汇多样性测量）和HDD（移动平均类型-标记比）方法计算文本词汇多样性。 |
| [NgramSampleEvaluator](NgramSampleEvaluator.md) | 计算文本中n-gram的重复比例，评估文本冗余度。 |
| [PerspectiveSampleEvaluator](PerspectiveSampleEvaluator.md) | 使用Perspective API评估文本的毒性，返回毒性概率，得分越高表明文本毒性越高。 |
| [PresidioSampleEvaluator](PresidioSampleEvaluator.md) | 使用Microsoft Presidio模型识别文本中的个人身份信息(PII)，返回检测到的PII实体数量。支持多种实体类型如姓名、邮箱、电话号码等，基于dslim/bert-base-NER模型实现。适用于评估文本的隐私安全风险。 |
| [Task2VecDatasetEvaluator](Task2VecDatasetEvaluator.md) | 使用Task2Vec方法评估数据集的多样性，通过计算样本嵌入的余弦距离矩阵来量化多样性。 |
| [VendiDatasetEvaluator](VendiDatasetEvaluator.md) | 通过计算VendiScore来评估数据集的多样性，使用BERT和SimCSE模型生成嵌入并计算分数。 |

## 相关流水线

按目标选择示例；实例中的参数和提示词服从当前任务约束。

- [text_synthesis_and_quality_pipelines.md](../../../../examples/text_synthesis_and_quality_pipelines.md)
