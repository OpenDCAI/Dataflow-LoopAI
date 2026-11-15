# 过滤与选样 / 通用文本质量与清洗

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [AlphaWordsFilter](AlphaWordsFilter.md) | 该算子用于验证文本中字母单词的比率是否达到阈值，支持NLTK分词或简单空格分割两种模式。 |
| [BlocklistFilter](BlocklistFilter.md) | 该算子使用特定语言的阻止列表进行文本过滤，支持可选的分词器进行单词级匹配。 |
| [CapitalWordsFilter](CapitalWordsFilter.md) | 该算子用于检查文本中大写单词的比率是否超过阈值，支持可选的分词器进行单词识别。 |
| [CharNumberFilter](CharNumberFilter.md) | 该算子用于验证文本在去除空白字符后的字符数量是否达到最小阈值。 |
| [ColonEndFilter](ColonEndFilter.md) | 该算子用于检查文本是否以冒号结尾，常用于判断问题是否为不完整的提问。 |
| [ContentNullFilter](ContentNullFilter.md) | 该算子用于过滤空值、空字符串或仅包含空白字符的文本，确保输入数据的有效性。 |
| [CurlyBracketFilter](CurlyBracketFilter.md) | 该算子用于检测文本中是否存在过多的花括号使用，通过花括号数量与文本长度的比率进行过滤。 |
| [HashDeduplicateFilter](HashDeduplicateFilter.md) | 使用多种哈希函数对文本进行精确去重，支持md5、sha256或xxh3算法。通过计算文本的哈希值识别重复数据。 |
| [HtmlEntityFilter](HtmlEntityFilter.md) | 该算子用于检测并过滤包含HTML实体（如&amp;、&lt;、&gt;等）的文本，确保内容不包含标记语言元素。 |
| [IDCardFilter](IDCardFilter.md) | 该算子用于检测并过滤包含身份证相关术语的文本，使用正则表达式匹配身份证号码模式以保护敏感信息。 |
| [LLMLanguageFilter](LLMLanguageFilter.md) | Operator for filtering text based on language using LLM. |
| [LangkitFilter](LangkitFilter.md) | 基于LangkitScorer打分器的得分对数据进行过滤。使用Langkit工具包计算11种文本统计信息，帮助评估文本结构复杂性和可读性。 |
| [LanguageFilter](LanguageFilter.md) | 使用FastText语言识别模型过滤数据。下载并加载预训练的FastText语言识别模型，检查文本的语言是否在允许的语言列表中。 |
| [LexicalDiversityFilter](LexicalDiversityFilter.md) | 基于LexicalDiversityScorer打分器的得分对数据进行过滤。使用MTLD（移动平均类型-令牌比）和HDD（超几何分布多样性）两种方法计算词汇多样性，高分代表更丰富的词汇使用。 |
| [LineEndWithEllipsisFilter](LineEndWithEllipsisFilter.md) | 该算子用于检测并过滤以省略号(...)或(……)结尾的文本行，常用于识别不完整的表述。 |
| [LineStartWithBulletpointFilter](LineStartWithBulletpointFilter.md) | 该算子用于检测并过滤以各种项目符号符号开头的文本行，使用Unicode字符匹配结合比率阈值进行过滤。 |
| [LineWithJavascriptFilter](LineWithJavascriptFilter.md) | 该算子用于识别并过滤包含'javascript'引用的文本，通过关键词匹配和阈值判断进行内容过滤。 |
| [LoremIpsumFilter](LoremIpsumFilter.md) | 该算子用于检测并过滤包含占位文本（如'lorem ipsum'）的文本，使用正则表达式模式匹配并结合阈值过滤。 |
| [MeanWordLengthFilter](MeanWordLengthFilter.md) | 该算子用于检查文本中单词的平均长度是否在指定范围内，通过字符总数除以单词数量计算平均值。 |
| [MinHashDeduplicateFilter](MinHashDeduplicateFilter.md) | 结合MinHash与LSH（局部敏感哈希）实现高效近似去重。将文本转换为MinHash签名，使用LSH快速查找相似文本，实现大规模数据集的近似去重。 |
| [NgramFilter](NgramFilter.md) | 基于NgramScorer打分器的得分对数据进行过滤。计算文本中n-gram的重复比例，得分越高表示重复比例越低，文本冗余度越小。 |
| [NgramHashDeduplicateFilter](NgramHashDeduplicateFilter.md) | 结合n-gram技术与哈希算法识别相似文本，实现近似去重。将文本分割为多个n-gram片段，计算每个片段的哈希值，通过比较哈希集合的相似度来判断文本相似性。 |
| [NoPuncFilter](NoPuncFilter.md) | 该算子用于确保文本包含足够的标点符号，通过统计句子间最大单词数量进行过滤。 |
| [PerspectiveFilter](PerspectiveFilter.md) | 基于PerspectiveScorer打分器的得分对数据进行过滤使用Perspective API评估文本的毒性，返回毒性概率，得分越高表明文本毒性越高。 |
| [PresidioFilter](PresidioFilter.md) | 基于PresidioScorer打分器的得分对数据进行过滤。使用Microsoft Presidio模型识别文本中的私人实体(PII)，返回PII信息个数。 |
| [SemDeduplicateFilter](SemDeduplicateFilter.md) | 基于BERT语义相似度识别语义重复文本，执行近似去重操作。通过计算文本嵌入向量间的余弦相似度，识别语义相似的文本并保留唯一样本。 |
| [SentenceNumberFilter](SentenceNumberFilter.md) | 该算子用于检查文本中的句子数量是否在指定范围内，使用正则表达式匹配句子结束符号(。！？.!?)进行分割。 |
| [SimHashDeduplicateFilter](SimHashDeduplicateFilter.md) | 使用SimHash算法通过汉明距离识别相似文本，执行近似去重操作。将文本转换为固定长度的指纹，通过计算指纹间的汉明距离判断文本相似度。 |
| [SpecialCharacterFilter](SpecialCharacterFilter.md) | 该算子用于移除包含特殊/unicode字符的文本，使用预定义模式检测非标准字符以确保文本规范性。 |
| [StopWordFilter](StopWordFilter.md) | 该算子用于验证文本中停用词的比率是否高于阈值，使用NLTK分词器进行单词分割和停用词识别。 |
| [SymbolWordRatioFilter](SymbolWordRatioFilter.md) | 该算子用于检查文本中特定符号(#, ..., …)与单词数量的比率是否超过阈值，过滤符号使用过多的文本。 |
| [UniqueWordsFilter](UniqueWordsFilter.md) | 该算子用于检查文本中唯一单词的比率是否达到阈值，通过集合操作计算唯一单词数量与总单词数量的比率。 |
| [WatermarkFilter](WatermarkFilter.md) | 该算子用于检测并移除包含版权/水印内容的文本，使用指定关键词列表识别受保护内容。 |
| [WordNumberFilter](WordNumberFilter.md) | 该算子用于过滤单词数量不在指定范围内的文本，通过空格分割计算单词数量。 |

## 相关流水线

按目标选择示例；实例中的参数和提示词服从当前任务约束。

- [text_synthesis_and_quality_pipelines.md](../../../../examples/text_synthesis_and_quality_pipelines.md)
