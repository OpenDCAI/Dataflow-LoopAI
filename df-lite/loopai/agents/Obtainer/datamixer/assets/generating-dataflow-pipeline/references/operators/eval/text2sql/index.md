# 评估与分类 / Text2SQL 与数据库

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [SQLComponentClassifier](SQLComponentClassifier.md) | 根据SQL的组件数量和复杂度，评估SQL的难度。 |
| [SQLExecutionClassifier](SQLExecutionClassifier.md) | 让模型根据自然语言问题、数据库Schema和提示词，多次生成SQL，通过生成SQL的准确率，评估该问题对于模型的难度。 |

## 相关流水线

按目标选择示例；实例中的参数和提示词服从当前任务约束。

- [text2sql_text_pipelines.md](../../../../examples/text2sql_text_pipelines.md)

Text2SQL 数据库准备、badcase 能力种子提取属于输入准备。原生生成与验证链参见上述示例；调用 DatabaseManager 时使用同一真实数据库，保留只读执行证据与数据库来源。
