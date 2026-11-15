# SQLExecutionFilter

[返回领域目录](index.md) · 过滤与选样 / Text2SQL 与数据库

对条目进行过滤，在数据库中执行SQL，筛选掉不可执行的条目。

输入参数：
- input_sql_key: 输入SQL列名
- input_db_id_key: 输入数据库ID列名

## 导入与源码

```python
from dataflow.operators.text2sql.filter.sql_execution_filter import SQLExecutionFilter
```

源码：`dataflow/operators/text2sql/filter/sql_execution_filter.py:13`；SHA-256：`13c9670c20e35f3b6ad1f5b341bcd72e7e71fe8a36f8d53dc56be551450215a4`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
SQLExecutionFilter(database_manager: DatabaseManager)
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

核对实现与参数，不要与 SQLExecutabilityFilter 混用；在同一数据库上执行并保留诊断。
