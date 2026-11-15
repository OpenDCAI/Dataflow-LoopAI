# 清洗与改写 / 指令微调数据

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [CondorRefiner](CondorRefiner.md) | 两阶段优化指令回复质量：第一阶段调用API生成对回复的评论，第二阶段利用评论调用API改写回复，提升指令对质量。通过迭代优化提高问答对的整体质量。输入参数： |

## 相关流水线

按目标选择示例；实例中的参数和提示词服从当前任务约束。

- [text_synthesis_and_quality_pipelines.md](../../../../examples/text_synthesis_and_quality_pipelines.md)
