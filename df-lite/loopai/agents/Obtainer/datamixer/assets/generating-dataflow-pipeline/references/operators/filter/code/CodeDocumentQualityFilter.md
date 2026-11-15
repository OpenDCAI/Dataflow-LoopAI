# CodeDocumentQualityFilter

[返回领域目录](index.md) · 过滤与选样 / 代码

基于CodeDocumentQualitySampleEvaluator的得分应用综合文档级质量过滤规则，移除低质量代码和文本样本。

评估指标：
- 内容长度：字符数、词数、行数范围检查
- 重复模式：重复行比例、2-10gram重复比例
- 字符组成：花括号比例、全大写单词比例
- 文本熵值：单字符熵值检查
- 综合文档质量得分：0-1，1表示通过所有质量检查

输入参数：
- input_key: 输入字段名（需要包含'text'、'filename'、'language'列）
- output_key: 输出标签字段名 (默认: 'doc_quality_filter_label')
- min_score: 最小文档质量得分阈值 (默认: 1.0)
- max_score: 最大文档质量得分阈值 (默认: 1.0)
- thresholds: 可选的阈值字典，用于覆盖默认阈值

输出参数：
- 过滤后的DataFrame，仅保留文档质量得分在指定范围内的样本
- 返回包含文档质量得分标签字段名的列表

## 导入与源码

```python
from dataflow.operators.code.filter.code_doc_quality_filter import CodeDocumentQualityFilter
```

源码：`dataflow/operators/code/filter/code_doc_quality_filter.py:15`；SHA-256：`c4212f3396b0de1e06bcb0c20f5a79d5a5114a0e5726024e68205e11e40f4f60`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
CodeDocumentQualityFilter(min_score: float=1.0, max_score: float=1.0, thresholds: Dict[str, Any]=None)
run(storage: DataFlowStorage, input_key: str, output_key: str='doc_quality_filter_label') -> List[str]
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'doc_quality_filter_label'` |

## 执行与返回

Applies document-level quality filtering rules using evaluator scores.

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`, `pandas`。
