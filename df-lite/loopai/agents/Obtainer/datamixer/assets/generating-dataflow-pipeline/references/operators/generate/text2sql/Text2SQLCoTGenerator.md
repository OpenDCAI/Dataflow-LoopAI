# Text2SQLCoTGenerator

[返回领域目录](index.md) · 生成与构造 / Text2SQL 与数据库

对于每个条目，生成从自然语言问题和数据库Schema到SQL的CoT长链路推理过程。生成sampling_num条推理轨迹，但是不做验证输入参数：
- input_sql_key: 输入SQL列名
- input_question_key: 输入问题列名
- input_db_id_key: 输入数据库ID列名

输出参数：
- output_cot_key: 输出CoT列名

## 导入与源码

```python
from dataflow.operators.text2sql.generate.text2sql_cot_generator import Text2SQLCoTGenerator
```

源码：`dataflow/operators/text2sql/generate/text2sql_cot_generator.py:17`；SHA-256：`5aee94768ebcc8f3664d6d4232e620e5f6068c3745db5424e982dc35f07b2b45`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
Text2SQLCoTGenerator(llm_serving: LLMServingABC, database_manager: DatabaseManager, prompt_template: Union[Text2SQLCotGeneratorPrompt, DIYPromptABC]=None, sampling_num: int=3)
run(storage: DataFlowStorage, input_sql_key: str='SQL', input_question_key: str='question', input_db_id_key: str='db_id', input_evidence_key: str='evidence', output_cot_key: str='cot_reasoning')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_sql_key` | `'SQL'` |
| `input_question_key` | `'question'` |
| `input_db_id_key` | `'db_id'` |
| `input_evidence_key` | `'evidence'` |
| `output_cot_key` | `'cot_reasoning'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[]`
- `['cot_responses']`

## Prompt / 装饰器约束

```python
prompt_restrict(Text2SQLCotGeneratorPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
