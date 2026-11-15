# SQLExecutionClassifier

[返回领域目录](index.md) · 评估与分类 / Text2SQL 与数据库

让模型根据自然语言问题、数据库Schema和提示词，多次生成SQL，通过生成SQL的准确率，评估该问题对于模型的难度。

输入参数：
- input_db_id_key: 输入数据库ID列名
- input_sql_key: 输入SQL列名
- input_prompt_key: 输入prompt列名

输出参数：
- output_difficulty_key: 输出难度列名

## 导入与源码

```python
from dataflow.operators.text2sql.eval.sql_execution_classifier import SQLExecutionClassifier
```

源码：`dataflow/operators/text2sql/eval/sql_execution_classifier.py:15`；SHA-256：`c53732b40e28ed81476598738a1b32a9c6f83d626bd6ebbfd8decd46a1f8ce65`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
SQLExecutionClassifier(llm_serving: LLMServingABC, database_manager: DatabaseManager, num_generations: int=10, difficulty_thresholds: list=[2, 5, 9], difficulty_labels: list=['extra', 'hard', 'medium', 'easy'])
run(storage: DataFlowStorage, input_db_id_key: str='db_id', input_sql_key: str='SQL', input_prompt_key: str='prompt', output_difficulty_key: str='sql_execution_difficulty')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_db_id_key` | `'db_id'` |
| `input_sql_key` | `'SQL'` |
| `input_prompt_key` | `'prompt'` |
| `output_difficulty_key` | `'sql_execution_difficulty'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_difficulty_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`, `tqdm`。
