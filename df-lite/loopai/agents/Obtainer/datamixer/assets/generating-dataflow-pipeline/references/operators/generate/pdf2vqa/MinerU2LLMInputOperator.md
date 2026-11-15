# MinerU2LLMInputOperator

[返回领域目录](index.md) · 生成与构造 / PDF 与视觉问答

MinerU格式转换为LLM输入格式算子。将MinerU生成的内容列表JSON文件转换为适合LLM处理的格式，包括展平列表项并重新编号。

## 导入与源码

```python
from dataflow.operators.pdf2vqa.generate.mineru_to_llm_input_operator import MinerU2LLMInputOperator
```

源码：`dataflow/operators/pdf2vqa/generate/mineru_to_llm_input_operator.py:9`；SHA-256：`24398f752908c79e2d0bb99f3fce43e1bb33f0a8d490853e801934083ea487a9`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
MinerU2LLMInputOperator()
run(storage: DataFlowStorage, input_markdown_path_key, output_converted_layout_key)
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_markdown_path_key` | 必填 |
| `output_converted_layout_key` | 必填 |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。
