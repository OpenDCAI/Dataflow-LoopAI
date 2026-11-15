# Text2SQLCorrespondenceFilter

[返回领域目录](index.md) · 过滤与选样 / Text2SQL 与数据库

对条目进行过滤，检测SQL和自然语言问题是否对应。

输入参数：
- input_sql_key: 输入SQL列名
- input_db_id_key: 输入数据库ID列名
- input_question_key: 输入问题列名

## 导入与源码

```python
from dataflow.operators.text2sql.filter.text2sql_correspondence_filter import Text2SQLCorrespondenceFilter
```

源码：`dataflow/operators/text2sql/filter/text2sql_correspondence_filter.py:17`；SHA-256：`8788dfd95c1fde7915ddb81ab2c758227a8f3e70ff4a4e12aad7d8a689612ba9`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
Text2SQLCorrespondenceFilter(llm_serving: LLMServingABC, database_manager: DatabaseManager, prompt_template: Union[Text2SQLCorrespondenceFilterPrompt, DIYPromptABC]=None)
run(storage: DataFlowStorage, input_sql_key: str='SQL', input_db_id_key: str='db_id', input_question_key: str='question', input_evidence_key: str='evidence')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_sql_key` | `'SQL'` |
| `input_db_id_key` | `'db_id'` |
| `input_question_key` | `'question'` |
| `input_evidence_key` | `'evidence'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[]`

## Prompt / 装饰器约束

```python
prompt_restrict(Text2SQLCorrespondenceFilterPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`tqdm`。

## 使用注意

检查问题、证据与 SQL 对应性；上游 SQL 的执行验证和只读检查仍需独立保留。
