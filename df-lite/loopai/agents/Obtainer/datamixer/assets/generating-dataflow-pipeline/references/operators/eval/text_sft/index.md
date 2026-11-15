# 评估与分类 / 指令微调数据

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [AlpagasusSampleEvaluator](AlpagasusSampleEvaluator.md) | 通过调用GPT评估指令的质量，返回一个质量得分，得分越高表明指令的质量越高。 |
| [DeitaComplexitySampleEvaluator](DeitaComplexitySampleEvaluator.md) | 基于Llama模型的Deita指令复杂性评估器，通过生成1-6分的复杂性评分评估指令难度。 |
| [DeitaQualitySampleEvaluator](DeitaQualitySampleEvaluator.md) | 基于Llama模型的Deita指令质量评估器，通过生成1-6分的质量评分评估指令质量。 |
| [InstagSampleEvaluator](InstagSampleEvaluator.md) | 使用Instag评分器评估指令的内容多样性和意图标签。通过分析指令文本生成相关标签，标签数量越多表示内容多样性越大，同时返回标签的详细解释。基于OFA-Sys/InsTagger模型实现。 |
| [MMDDatasetEvaluator](MMDDatasetEvaluator.md) | 使用最大均值差异 (MMD) 方法评估两个数据集之间的分布差异。 |
| [RMSampleEvaluator](RMSampleEvaluator.md) | 基于人类偏好数据训练的奖励模型(OpenAssistant/reward-model-deberta-v3-large-v2)对文本质量进行打分，高分代表质量较高。模型输入为指令和响应文本对，输出0-1之间的奖励分数，反映人类对文本质量的偏好判断。 |
| [SuperfilteringSampleEvaluator](SuperfilteringSampleEvaluator.md) | 使用Superfiltering方法评估指令的跟随难度，基于GPT-2模型计算条件困惑度与独立困惑度的比值，得分越高表示指令越难跟随。该方法通过比较指令条件下的响应困惑度与独立响应困惑度，评估指令的清晰度和跟随难度。 |
| [TreeinstructSampleEvaluator](TreeinstructSampleEvaluator.md) | 通过生成语法树的节点数来衡量指令复杂性，节点越多表示指令越复杂。 |

## 相关流水线

按目标选择示例；实例中的参数和提示词服从当前任务约束。

- [text_synthesis_and_quality_pipelines.md](../../../../examples/text_synthesis_and_quality_pipelines.md)
