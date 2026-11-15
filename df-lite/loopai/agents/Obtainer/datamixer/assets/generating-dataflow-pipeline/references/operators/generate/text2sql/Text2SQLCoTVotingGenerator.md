# Text2SQLCoTVotingGenerator

[返回领域目录](index.md) · 生成与构造 / Text2SQL 与数据库

After Text2SQLCoTGenerator, execute SQL for each cot_responses and vote by execution consistency to select final cot_reasoning.

输入参数：
- input_cot_responses_key: 输入候选 CoT 列表列名（默认 cot_responses）
- input_db_id_key: 输入数据库 ID 列名

输出参数：
- output_cot_key: 输出最终 CoT 列名（默认 cot_reasoning）

## 导入与源码

```python
from dataflow.operators.text2sql.generate.text2sql_cot_voting_generator import Text2SQLCoTVotingGenerator
```

源码：`dataflow/operators/text2sql/generate/text2sql_cot_voting_generator.py:86`；SHA-256：`122200dcc753bdb158948b4b85c6af136648674adacb127229f98d225c8ca094`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
Text2SQLCoTVotingGenerator(database_manager: DatabaseManager)
run(storage: DataFlowStorage, input_cot_responses_key: str='cot_responses', input_db_id_key: str='db_id', output_cot_key: str='cot_reasoning')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_cot_responses_key` | `'cot_responses'` |
| `input_db_id_key` | `'db_id'` |
| `output_cot_key` | `'cot_reasoning'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_cot_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
