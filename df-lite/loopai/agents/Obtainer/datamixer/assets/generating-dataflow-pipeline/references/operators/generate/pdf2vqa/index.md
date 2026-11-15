# 生成与构造 / PDF 与视觉问答

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [LLMOutputParser](LLMOutputParser.md) | LLM输出解析算子。将LLM生成的包含题目和答案ID的响应文本，转换为结构化的QA列表，并复制相关图片到输出目录。 |
| [MinerU2LLMInputOperator](MinerU2LLMInputOperator.md) | MinerU格式转换为LLM输入格式算子。将MinerU生成的内容列表JSON文件转换为适合LLM处理的格式，包括展平列表项并重新编号。 |
| [PDF_Merger](PDF_Merger.md) | PDF 文件合并算子。输入 PDF 路径列表，按顺序合并为一个 PDF 文件，并保存到指定目录。 |
| [QA_Merger](QA_Merger.md) | QA对合并算子。将问题和答案的QA列表进行合并，生成最终的QA对文件，并转换为Markdown格式。 |
| [VQAFormatter](VQAFormatter.md) | VQA提取器 - 将JSONL格式的视觉问答数据转换为ShareGPT多模态微调格式 |
