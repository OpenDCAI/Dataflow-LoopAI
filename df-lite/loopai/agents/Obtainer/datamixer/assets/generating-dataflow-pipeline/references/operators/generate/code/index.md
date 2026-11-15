# 生成与构造 / 代码

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [CodeCodeToInstructionGenerator](CodeCodeToInstructionGenerator.md) | 该算子用于分析代码片段并反向生成可能产生该代码的人类指令。 |
| [CodeEnhancementInstructionGenerator](CodeEnhancementInstructionGenerator.md) | 该算子用于增强人类指令，将不同输出格式的任务统一为生成完整函数。 |
| [CodeInstructionGenerator](CodeInstructionGenerator.md) | 该算子用于生成新的指令,从数据池中随机抽取few-shot样本,生成类似难度的指令。 |
| [CodeInstructionToCodeGenerator](CodeInstructionToCodeGenerator.md) | 该算子根据给定的人类指令生成相应的代码片段。 |

## 相关流水线

按目标选择示例；实例中的参数和提示词服从当前任务约束。

- [code_text_pipelines.md](../../../../examples/code_text_pipelines.md)
