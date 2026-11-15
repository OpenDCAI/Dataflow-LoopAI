# QA_Merger

[返回领域目录](index.md) · 生成与构造 / PDF 与视觉问答

QA对合并算子。将问题和答案的QA列表进行合并，生成最终的QA对文件，并转换为Markdown格式。

## 导入与源码

```python
from dataflow.operators.pdf2vqa.generate.qa_merger import QA_Merger
```

源码：`dataflow/operators/pdf2vqa/generate/qa_merger.py:11`；SHA-256：`44f985ad4725c0d7cce21cbff604cf68e317210db6458ea962a1a29f24d4a488`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
QA_Merger(output_dir, strict_title_match=False)
run(storage: DataFlowStorage, input_qalist_path_key, input_name_key, output_merged_qalist_path_key, output_merged_md_path_key, output_qa_item_key='qa_item')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_qalist_path_key` | 必填 |
| `input_name_key` | 必填 |
| `output_merged_qalist_path_key` | 必填 |
| `output_merged_md_path_key` | 必填 |
| `output_qa_item_key` | `'qa_item'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。
