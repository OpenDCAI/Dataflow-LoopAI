# PDF_Merger

[返回领域目录](index.md) · 生成与构造 / PDF 与视觉问答

PDF 文件合并算子。输入 PDF 路径列表，按顺序合并为一个 PDF 文件，并保存到指定目录。

## 导入与源码

```python
from dataflow.operators.pdf2vqa.generate.pdf_merger import PDF_Merger
```

源码：`dataflow/operators/pdf2vqa/generate/pdf_merger.py:8`；SHA-256：`13f39236fee8a1a3d5cc4dea7d0d4c7bcd0de0a44fa9e50376aaa3e9d2eedb70`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
PDF_Merger(output_dir: str)
run(storage: DataFlowStorage, input_pdf_list_key: str, input_name_key: str, output_pdf_path_key: str)
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_pdf_list_key` | 必填 |
| `input_name_key` | 必填 |
| `output_pdf_path_key` | 必填 |

## 执行与返回

执行合并逻辑。

:param input_pdf_list_key: DataFrame 中存放 PDF 路径列表 (str或list[str]) 的列名
:param input_name_key: DataFrame 中用于命名的列名（如文件名或ID）
:param output_pdf_path_key: 合并后结果路径存入的列名

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pypdf`。
