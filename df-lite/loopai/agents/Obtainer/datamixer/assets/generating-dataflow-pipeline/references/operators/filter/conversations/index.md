# 过滤与选样 / 对话与函数调用

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [CompositionTaskFilter](CompositionTaskFilter.md) | 根据组合任务及其子任务，使用LLM服务判断组合任务是否具备可行性与完备性，从而进行可运行任务的筛选。 |

## 相关流水线

按目标选择示例；实例中的参数和提示词服从当前任务约束。

- [function_call_text_pipeline.md](../../../../examples/function_call_text_pipeline.md)
- [text_synthesis_and_quality_pipelines.md](../../../../examples/text_synthesis_and_quality_pipelines.md)
