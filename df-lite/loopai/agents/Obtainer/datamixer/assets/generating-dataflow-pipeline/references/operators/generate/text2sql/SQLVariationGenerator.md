# SQLVariationGenerator

[返回领域目录](index.md) · 生成与构造 / Text2SQL 与数据库

对于每个条目，基于已有的SQL，指导模型生成SQL的变种，即在原有SQL的基础上，进行数据替换、函数变换、难度变换等操作，生成更加丰富的SQL。

输入参数：
- input_sql_key: SQL列名
- input_db_id_key: 数据库ID列名

## 导入与源码

```python
from dataflow.operators.text2sql.generate.sql_variation_generator import SQLVariationGenerator
```

源码：`dataflow/operators/text2sql/generate/sql_variation_generator.py:20`；SHA-256：`1939c33ea8afebe6b41901ab7111a2d73e70d091eab03bc3cbdcf38bf5eca19b`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
SQLVariationGenerator(llm_serving: LLMServingABC, database_manager: DatabaseManager, num_variations: int=10, prompt_template: Union[SQLVariationGeneratorPrompt, DIYPromptABC]=None)
run(storage: DataFlowStorage, input_sql_key: str='SQL', input_db_id_key: str='db_id', output_sql_variation_type_key: str='sql_variation_type')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_sql_key` | `'SQL'` |
| `input_db_id_key` | `'db_id'` |
| `output_sql_variation_type_key` | `'sql_variation_type'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.input_sql_key, self.input_db_id_key, self.output_sql_variation_type_key]`

## Prompt / 装饰器约束

```python
prompt_restrict(SQLVariationGeneratorPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`, `tqdm`。
