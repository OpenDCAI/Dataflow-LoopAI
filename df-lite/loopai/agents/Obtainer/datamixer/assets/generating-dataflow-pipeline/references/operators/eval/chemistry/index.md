# 评估与分类 / 化学文本与 SMILES

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [SmilesEquivalenceDatasetEvaluator](SmilesEquivalenceDatasetEvaluator.md) | 评估 golden_label 与 synth_smiles 的 SMILES 等价性并计算分数。逐块输出 final_result、块内得分与准确率，并统计全局总分。 |

## 相关流水线

按目标选择示例；实例中的参数和提示词服从当前任务约束。

- [chemistry_smiles_text_pipeline.md](../../../../examples/chemistry_smiles_text_pipeline.md)
