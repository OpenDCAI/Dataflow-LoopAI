# Text2SQL 数据库资产准备

源数据提供 schema/DDL 和数据库内容。准备可执行 SQLite 数据库或隔离副本，
大型数据库保留文件路径，避免展开成庞大行 JSON。数据库复制、schema 整理与能力
种子提取属于输入准备；pipeline 使用原生 DataFlow 算子，按实际 API 选择
DatabaseManager、SQLGenerator、SQLExecutabilityFilter、Text2SQLQuestionGenerator
和 Text2SQLCorrespondenceFilter 等。允许生成新样本，报告实际数据库与验证结果。

按任务提供的真实数据库路径准备输入与 manifest，记录数据库、schema 和能力种子。
不要把 benchmark 原题、gold SQL 或模型预测放进生成输入。外层仍按 DataFlow MCP
试跑交付和 chunk 全量命令执行。
