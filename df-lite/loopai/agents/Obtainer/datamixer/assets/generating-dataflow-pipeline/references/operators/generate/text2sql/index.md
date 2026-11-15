# 生成与构造 / Text2SQL 与数据库

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [SQLByColumnGenerator](SQLByColumnGenerator.md) | 基于数据库信息，合成SQL，覆盖不同的难度、数据库Schema、函数和风格。 |
| [SQLGenerator](SQLGenerator.md) | 基于数据库信息，合成SQL，覆盖不同的难度、数据库Schema、函数和风格。 |
| [SQLVariationGenerator](SQLVariationGenerator.md) | 对于每个条目，基于已有的SQL，指导模型生成SQL的变种，即在原有SQL的基础上，进行数据替换、函数变换、难度变换等操作，生成更加丰富的SQL。 |
| [Text2SQLCoTGenerator](Text2SQLCoTGenerator.md) | 对于每个条目，生成从自然语言问题和数据库Schema到SQL的CoT长链路推理过程。生成sampling_num条推理轨迹，但是不做验证输入参数： |
| [Text2SQLCoTVotingGenerator](Text2SQLCoTVotingGenerator.md) | After Text2SQLCoTGenerator, execute SQL for each cot_responses and vote by execution consistency to select final cot_reasoning. |
| [Text2SQLPromptGenerator](Text2SQLPromptGenerator.md) | 从数据库提取Schema信息，结合自然语言问题生成提示词。其中提示词模版支持自定义。 |
| [Text2SQLQuestionGenerator](Text2SQLQuestionGenerator.md) | 对于每个条目，如果自然语言问题为空，生成SQL对应的自然语言问题。为保证正确，生成多个候选问题，并选择最优的。 |

## 相关流水线

按目标选择示例；实例中的参数和提示词服从当前任务约束。

- [text2sql_text_pipelines.md](../../../../examples/text2sql_text_pipelines.md)

Text2SQL 数据库准备、badcase 能力种子提取属于输入准备。原生生成与验证链参见上述示例；调用 DatabaseManager 时使用同一真实数据库，保留只读执行证据与数据库来源。
