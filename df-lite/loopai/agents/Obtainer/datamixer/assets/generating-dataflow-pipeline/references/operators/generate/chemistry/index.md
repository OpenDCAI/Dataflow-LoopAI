# 生成与构造 / 化学文本与 SMILES

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [ExtractSmilesFromTextGenerator](ExtractSmilesFromTextGenerator.md) | ExtractSmilesFromText 用于从 OCR 文本中抽取或解析化学分子的 SMILES 表达式。算子会根据给定的提示模板（prompt_template），结合文本内容和（可选的）单体缩写信息，调用大语言模型完成解析与结构化，并将结果以 JSON 格式写回到指定列。 |

## 相关流水线

按目标选择示例；实例中的参数和提示词服从当前任务约束。

- [chemistry_smiles_text_pipeline.md](../../../../examples/chemistry_smiles_text_pipeline.md)
