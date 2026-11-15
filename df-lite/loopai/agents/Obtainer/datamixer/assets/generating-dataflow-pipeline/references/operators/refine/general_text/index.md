# 清洗与改写 / 通用文本质量与清洗

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [HtmlEntityRefiner](HtmlEntityRefiner.md) | 去除文本中的HTML实体，包括标准实体（如&nbsp;、&lt;）和各种变体形式（全角符号、中文分号等）。支持自定义需要移除的HTML实体列表。输入参数： |
| [HtmlUrlRemoverRefiner](HtmlUrlRemoverRefiner.md) | 去除文本中的URL链接和HTML标签，净化文本内容。使用正则表达式匹配并移除各种形式的URL和HTML标签。输入参数： |
| [LowercaseRefiner](LowercaseRefiner.md) | 将文本字段中的所有大写字符转换为小写，统一文本格式。对指定字段的文本内容进行全小写处理。输入参数： |
| [NERRefiner](NERRefiner.md) | 使用命名实体识别（NER）技术识别并屏蔽文本中的特定实体。使用spaCy的'en_core_web_sm'模型识别实体，并将其替换为对应的实体类型标签。输入参数： |
| [PIIAnonymizeRefiner](PIIAnonymizeRefiner.md) | 使用Presidio和BERT-NER模型识别并匿名化文本中的个人身份信息（PII）。支持多种PII类型的检测和匿名化处理。输入参数： |
| [ReferenceRemoverRefiner](ReferenceRemoverRefiner.md) | 删除文本中未闭合的引用标签和引用链接，包括<ref>标签和{{cite}}模板的各种完整和不完整形式。净化文本中的引用标记。输入参数： |
| [RemoveContractionsRefiner](RemoveContractionsRefiner.md) | 该算子用于扩展文本中的英语缩写词，将缩写形式转换为完整形式（例如将"can't"扩展为"cannot"）。 |
| [RemoveEmojiRefiner](RemoveEmojiRefiner.md) | 该算子用于去除文本中的Unicode图像表情符号，包括表情符号、杂项符号、交通符号、旗帜等各类图像符号。 |
| [RemoveEmoticonsRefiner](RemoveEmoticonsRefiner.md) | 该算子用于移除文本中的文本型表情符号，例如':-)'、':D'、':('等字符组合表情。 |
| [RemoveExtraSpacesRefiner](RemoveExtraSpacesRefiner.md) | 该算子用于移除文本中的多余空格，将连续的多个空格替换为单个空格，并去除文本前后的空白字符。 |
| [RemoveImageRefsRefiner](RemoveImageRefsRefiner.md) | 该算子用于去除文本中的图片引用格式，包括Markdown图片链接、图片编号、特殊符号组合等图像引用模式。 |
| [RemoveNumberRefiner](RemoveNumberRefiner.md) | 该算子用于移除文本中的数字字符，包括0-9的阿拉伯数字。 |
| [RemovePunctuationRefiner](RemovePunctuationRefiner.md) | 该算子用于移除文本中的标点符号，包括英文标点符号集合中的所有符号。 |
| [RemoveRepetitionsPunctuationRefiner](RemoveRepetitionsPunctuationRefiner.md) | 该算子用于移除文本中重复的标点符号，例如将"!!!"变为"!"，",,"变为","。 |
| [RemoveStopwordsRefiner](RemoveStopwordsRefiner.md) | 该算子用于移除文本中的英语停用词（如"the"，"is"，"in"等无实际意义的高频词汇）。 |
| [SpellingCorrectionRefiner](SpellingCorrectionRefiner.md) | 该算子用于通过SymSpell算法对文本中的拼写错误进行纠正，支持自定义编辑距离和词典路径。 |
| [StemmingLemmatizationRefiner](StemmingLemmatizationRefiner.md) | 该算子用于对文本进行词干提取或词形还原处理，将词语转换为其基本形式。 |
| [TextNormalizationRefiner](TextNormalizationRefiner.md) | 该算子用于规范化文本中的日期格式和货币格式，统一为标准表示形式。 |

## 相关流水线

按目标选择示例；实例中的参数和提示词服从当前任务约束。

- [text_synthesis_and_quality_pipelines.md](../../../../examples/text_synthesis_and_quality_pipelines.md)
