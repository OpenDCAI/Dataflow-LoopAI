# SQLComponentClassifier

[返回领域目录](index.md) · 评估与分类 / Text2SQL 与数据库

根据SQL的组件数量和复杂度，评估SQL的难度。

输入参数：
- input_sql_key: 输入SQL列名

输出参数：
- output_difficulty_key: 输出难度列名

## 导入与源码

```python
from dataflow.operators.text2sql.eval.sql_component_classifier import SQLComponentClassifier
```

源码：`dataflow/operators/text2sql/eval/sql_component_classifier.py:695`；SHA-256：`d1cfb629def2479e5f9a9bda342388e733470ee5bfb24cd7fe72524f6e7e806e`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
SQLComponentClassifier(difficulty_thresholds: list, difficulty_labels: list)
run(storage: DataFlowStorage, input_sql_key: str='SQL', output_difficulty_key: str='sql_component_difficulty')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_sql_key` | `'SQL'` |
| `output_difficulty_key` | `'sql_component_difficulty'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_difficulty_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`nltk`, `pandas`, `tqdm`。
