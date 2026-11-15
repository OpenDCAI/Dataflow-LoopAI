# PandasOperator

[返回领域目录](index.md) · 清洗与改写 / 通用文本与 QA / 检索

该算子支持通过多个自定义函数对 DataFrame 进行任意操作（如添加列、重命名、排序等）。

每个函数（通常为 lambda 表达式）接受一个 DataFrame 并返回一个修改后的 DataFrame。

输入参数：
- process_fn：一个函数列表，每个函数形式为 lambda df: ...，必须返回一个 DataFrame。

示例：
  - lambda df: df.assign(score2=df['score'] * 2)
  - lambda df: df.sort_values('score', ascending=False)

## 导入与源码

```python
from dataflow.operators.core_text.refine.pandas_operator import PandasOperator
```

源码：`dataflow/operators/core_text/refine/pandas_operator.py:8`；SHA-256：`6df4b28ed3cb32edef28e7716e8274a27f5def4ddb03828a379c340f83765b27`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
PandasOperator(process_fn: list)
run(storage: DataFlowStorage, output_key=None)
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `output_key` | `None` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `''`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。

## 使用注意

自定义转换可能改变行数或列；按实际输出计数并明确分支合并顺序，无固定 ID 或 lineage 列要求。
