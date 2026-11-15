# Text2SQLQuestionGenerator

[返回领域目录](index.md) · 生成与构造 / Text2SQL 与数据库

对于每个条目，如果自然语言问题为空，生成SQL对应的自然语言问题。为保证正确，生成多个候选问题，并选择最优的。

输入参数：
- input_sql_key: 输入SQL列名
- input_db_id_key: 数据库ID列名

输出参数：
- output_question_key: 输出问题列名

## 导入与源码

```python
from dataflow.operators.text2sql.generate.text2sql_question_generator import Text2SQLQuestionGenerator
```

源码：`dataflow/operators/text2sql/generate/text2sql_question_generator.py:19`；SHA-256：`9dcd72a98a691cb5bddec5107ded36c631b6d997ef9db6cc0935bbf53e7e422c`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
Text2SQLQuestionGenerator(llm_serving: LLMServingABC, embedding_serving: LLMServingABC, database_manager: DatabaseManager, question_candidates_num: int=5, prompt_template: Union[Text2SQLQuestionGeneratorPrompt, Text2VecSQLQuestionGeneratorPrompt, DIYPromptABC]=None)
run(storage: DataFlowStorage, input_sql_key: str='SQL', input_db_id_key: str='db_id', output_question_key: str='question', output_evidence_key: str='evidence')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_sql_key` | `'SQL'` |
| `input_db_id_key` | `'db_id'` |
| `output_question_key` | `'question'` |
| `output_evidence_key` | `'evidence'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_question_key, self.output_evidence_key]`

## Prompt / 装饰器约束

```python
prompt_restrict(Text2SQLQuestionGeneratorPrompt, Text2VecSQLQuestionGeneratorPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`, `pandas`, `scipy`, `tqdm`。
