# 过滤与选样 / Text2SQL 与数据库

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [SQLExecutabilityFilter](SQLExecutabilityFilter.md) | SQLExecutabilityFilter |
| [SQLExecutionFilter](SQLExecutionFilter.md) | 对条目进行过滤，在数据库中执行SQL，筛选掉不可执行的条目。 |
| [Text2SQLCorrespondenceFilter](Text2SQLCorrespondenceFilter.md) | 对条目进行过滤，检测SQL和自然语言问题是否对应。 |

## 相关流水线

按目标选择示例；实例中的参数和提示词服从当前任务约束。

- [text2sql_text_pipelines.md](../../../../examples/text2sql_text_pipelines.md)

Text2SQL 数据库准备、badcase 能力种子提取属于输入准备。原生生成与验证链参见上述示例；调用 DatabaseManager 时使用同一真实数据库，保留只读执行证据与数据库来源。
