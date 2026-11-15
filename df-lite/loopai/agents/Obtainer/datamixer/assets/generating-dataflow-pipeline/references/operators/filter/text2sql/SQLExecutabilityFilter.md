# SQLExecutabilityFilter

[返回领域目录](index.md) · 过滤与选样 / Text2SQL 与数据库

原生 text2sql filter 算子；行为以实现为准。

## 导入与源码

```python
from dataflow.operators.text2sql.filter.sql_executability_filter import SQLExecutabilityFilter
```

源码：`dataflow/operators/text2sql/filter/sql_executability_filter.py:14`；SHA-256：`afca12b964380b08804acbcb35ea6fda0defbc3274fe474ea6208d3f9c54fa92`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
SQLExecutabilityFilter(database_manager: DatabaseManager)
run(storage: DataFlowStorage, input_sql_key: str='SQL', input_db_id_key: str='db_id')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_sql_key` | `'SQL'` |
| `input_db_id_key` | `'db_id'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`, `tqdm`。

## 使用注意

在生成所用的同一数据库上验证 SQL；另行检查只读性，执行成功本身不证明题目与 SQL 语义对应。
