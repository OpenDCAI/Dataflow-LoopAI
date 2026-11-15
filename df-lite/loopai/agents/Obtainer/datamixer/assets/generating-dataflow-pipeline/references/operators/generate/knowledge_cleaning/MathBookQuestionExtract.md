# MathBookQuestionExtract

[返回领域目录](index.md) · 生成与构造 / 文档解析与知识清洗

该算子用于从数学教材PDF中提取问题和相关图片内容。它将PDF转换为图片，使用MinerU进行内容提取，然后组织图片并使用大语言模型分析内容，最终生成包含问题和图片的JSON和Markdown文件。
输入参数：
- llm_serving：VLM服务对象，需实现APIVLMServing_openai接口
- pdf_file_path：PDF文件路径
- output_file_name：输出文件名
- output_folder：输出文件夹路径
- MinerU_Backend：MinerU后端类型，默认为'vlm-sglang-engine'
- dpi：PDF转图片的分辨率，默认为300
- api_url：API服务URL
- key_name_of_api_key：API密钥的环境变量名
- model_name：使用的模型名称，默认为'o4-mini'
- max_workers：最大并行工作线程数，默认为20
输出参数：
- 返回布尔值表示处理是否成功
- 在指定文件夹生成JSON和Markdown格式的提取结果

## 导入与源码

```python
from dataflow.operators.knowledge_cleaning.generate.mathbook_question_extract import MathBookQuestionExtract
```

源码：`dataflow/operators/knowledge_cleaning/generate/mathbook_question_extract.py:21`；SHA-256：`bfcdd33977c3e7504d05581cfe31cfc8f86da9796dea78c8fa9365a0f1f306c4`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
MathBookQuestionExtract(llm_serving: APIVLMServing_openai, prompt_template: Union[MathbookQuestionExtractPrompt, DIYPromptABC]=MathbookQuestionExtractPrompt(), mineru_backend: str='vlm-vllm-engine', dpi: int=300, key_name_of_api_key: str='DF_API_KEY', model_name: str='o4-mini', max_workers: int=20)
run(storage: DataFlowStorage, input_pdf_file_path: str, output_file_name: str, output_folder: str)
```

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `True`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`fitz`, `mineru`, `openai`。
