# SQLGenerator

[返回领域目录](index.md) · 生成与构造 / Text2SQL 与数据库

基于数据库信息，合成SQL，覆盖不同的难度、数据库Schema、函数和风格。

输出参数：
- output_sql_key: 输出SQL列名
- output_db_id_key: 数据库ID列名

## 导入与源码

```python
from dataflow.operators.text2sql.generate.sql_generator import SQLGenerator
```

源码：`dataflow/operators/text2sql/generate/sql_generator.py:19`；SHA-256：`c21c74cff2f060ad29834f6abc3e6bf417a095062ba96a41e427f2e32d1b06d0`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
SQLGenerator(llm_serving: LLMServingABC, database_manager: DatabaseManager, generate_num: int=300, prompt_template: Union[SelectSQLGeneratorPrompt, SelectVecSQLGeneratorPrompt, DIYPromptABC]=None)
run(storage: DataFlowStorage, output_sql_key: str='SQL', output_db_id_key: str='db_id', output_sql_complexity_key: str='sql_complexity_type')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `output_sql_key` | `'SQL'` |
| `output_db_id_key` | `'db_id'` |
| `output_sql_complexity_key` | `'sql_complexity_type'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_sql_key, self.output_db_id_key, self.output_sql_complexity_key]`

## Prompt / 装饰器约束

```python
prompt_restrict(SelectSQLGeneratorPrompt, SelectVecSQLGeneratorPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`, `tqdm`。

## 使用注意

依赖配置完成的 DatabaseManager 与真实数据库；按数据库生成新行，在报告中记录所用数据库。执行验证后再生成问题，gold 与 badcase 原文不得进入最终答案生成请求。
