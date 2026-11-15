# LLMOutputParser

[返回领域目录](index.md) · 生成与构造 / PDF 与视觉问答

LLM输出解析算子。将LLM生成的包含题目和答案ID的响应文本，转换为结构化的QA列表，并复制相关图片到输出目录。

## 导入与源码

```python
from dataflow.operators.pdf2vqa.generate.llm_output_parser import LLMOutputParser
```

源码：`dataflow/operators/pdf2vqa/generate/llm_output_parser.py:13`；SHA-256：`323c1a7a0aa9a5ada33780af965f15d715ce78463672b15f29461e55b3841e2b`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
LLMOutputParser(output_dir, intermediate_dir: str='intermediate')
run(storage: DataFlowStorage, input_response_path_key, input_converted_layout_path_key, input_name_key, output_qalist_path_key)
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_response_path_key` | 必填 |
| `input_converted_layout_path_key` | 必填 |
| `input_name_key` | 必填 |
| `output_qalist_path_key` | 必填 |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。
