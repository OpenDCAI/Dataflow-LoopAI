# ReasoningCategoryDatasetEvaluator

[返回领域目录](index.md) · 评估与分类 / 数学与通用推理

该算子用于统计数据集中的类别信息，包括主类别和次类别的分布情况。它计算每个类别的样本数量，并返回类别分布的统计结果。
输入参数：
- input_primary_category_key：主类别字段名，默认为'primary_category'
- input_secondary_category_key：次类别字段名，默认为'secondary_category'
输出参数：
- 返回包含类别统计信息的字典，主类别作为键，值为包含该类别样本数量和次类别分布的字典

## 导入与源码

```python
from dataflow.operators.reasoning.eval.reasoning_category_dataset_evaluator import ReasoningCategoryDatasetEvaluator
```

源码：`dataflow/operators/reasoning/eval/reasoning_category_dataset_evaluator.py:10`；SHA-256：`4a5f47fd4ce62761db68ef2b18f85b5d648e0abe599505b4702a2ea6a296ae05`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
ReasoningCategoryDatasetEvaluator()
run(storage: DataFlowStorage, input_primary_category_key: str='primary_category', input_secondary_category_key: str='secondary_category')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_primary_category_key` | `'primary_category'` |
| `input_secondary_category_key` | `'secondary_category'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `{}`
- `category_info`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
