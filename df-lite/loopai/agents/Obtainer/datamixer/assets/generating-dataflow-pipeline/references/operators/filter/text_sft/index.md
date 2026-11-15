# 过滤与选样 / 指令微调数据

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [AlpagasusFilter](AlpagasusFilter.md) | 基于AlpagasusScorer打分器的得分对数据进行过滤。通过调用GPT模型评估指令的质量，返回一个质量得分。 |
| [DeitaComplexityFilter](DeitaComplexityFilter.md) | 基于DeitaComplexityScorer打分器的得分对数据进行过滤。使用基于Llama模型的Deita指令复杂性评估器，评估指令的复杂程度。 |
| [DeitaQualityFilter](DeitaQualityFilter.md) | 基于DeitaQualityScorer打分器的得分对数据进行过滤。使用基于Llama模型的Deita指令质量评估器，评估指令的质量高低。 |
| [InstagFilter](InstagFilter.md) | 基于InstagScorer打分器的过滤算子。使用预训练的Instag模型对指令进行分析，返回标签的数量来评估指令的内容多样性。参数包括模型缓存目录(model_cache_dir)、计算设备(device)和最大新生成标记数(max_new_tokens)。过滤范围由min_score和max_score参数控制，标签越多表示内容多样性越大。 |
| [RMFilter](RMFilter.md) | 基于RMScorer打分器的得分对数据进行过滤。使用基于人类偏好数据训练的奖励模型对文本质量进行评分，高分代表质量较高。 |
| [SuperfilteringFilter](SuperfilteringFilter.md) | 使用Superfiltering评分器过滤掉低质量数据。基于GPT-2模型计算困惑度比值来评估指令跟随难度，比值越低表示指令越容易被模型理解和执行。 |
| [TreeinstructFilter](TreeinstructFilter.md) | 基于TreeinstructScore打分器的得分对数据进行过滤。通过生成语法树的节点数来衡量指令复杂性，节点越多表示指令越复杂。 |

## 相关流水线

按目标选择示例；实例中的参数和提示词服从当前任务约束。

- [text_synthesis_and_quality_pipelines.md](../../../../examples/text_synthesis_and_quality_pipelines.md)
