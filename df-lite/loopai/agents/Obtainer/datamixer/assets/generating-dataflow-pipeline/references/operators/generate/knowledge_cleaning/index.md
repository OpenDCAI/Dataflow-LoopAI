# 生成与构造 / 文档解析与知识清洗

[返回功能目录](../index.md)

第三级：选中具体算子后，只读取其文档以核对导入、构造参数、run 签名和字段。

| 原生算子 | 源码说明摘要 |
| --- | --- |
| [FileOrURLToMarkdownConverterAPI](FileOrURLToMarkdownConverterAPI.md) | 文件/URL 转 Markdown（MinerU API 版）：批量将输入源转换为 Markdown，并把生成的 Markdown 路径回写到 DataFrame。 |
| [FileOrURLToMarkdownConverterFlash](FileOrURLToMarkdownConverterFlash.md) | 文件/URL 转 Markdown（FlashMinerU 加速版）：使用 FlashMinerU 引擎批量解析 PDF/图片为 Markdown，并把生成的 Markdown 路径回写到 DataFrame。 |
| [FileOrURLToMarkdownConverterLocal](FileOrURLToMarkdownConverterLocal.md) | mineru_backend sets the backend engine for MinerU. Options include: |
| [KBCChunkGenerator](KBCChunkGenerator.md) | KBCChunkGenerator |
| [KBCChunkGeneratorBatch](KBCChunkGeneratorBatch.md) | KBCChunkGeneratorBatch |
| [KBCMultiHopQAGeneratorBatch](KBCMultiHopQAGeneratorBatch.md) | A processor for generating multi-hop question-answer pairs from user |
| [KBCTextCleaner](KBCTextCleaner.md) | 知识清洗算子：对原始知识内容进行标准化处理，包括HTML标签清理、特殊字符规范化、链接处理和结构优化，提升RAG知识库的质量。主要功能： |
| [KBCTextCleanerBatch](KBCTextCleanerBatch.md) | 知识清洗算子：对原始知识内容进行标准化处理，包括HTML标签清理、特殊字符规范化、链接处理和结构优化，提升RAG知识库的质量。主要功能： |
| [MathBookQuestionExtract](MathBookQuestionExtract.md) | 该算子用于从数学教材PDF中提取问题和相关图片内容。它将PDF转换为图片，使用MinerU进行内容提取，然后组织图片并使用大语言模型分析内容，最终生成包含问题和图片的JSON和Markdown文件。 |
| [QAExtractor](QAExtractor.md) | QA对提取器 - 将嵌套的QA_pairs转换为Alpaca微调格式 |
