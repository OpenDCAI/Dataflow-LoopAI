# Text2SQLPromptGenerator

[返回领域目录](index.md) · 生成与构造 / Text2SQL 与数据库

从数据库提取Schema信息，结合自然语言问题生成提示词。其中提示词模版支持自定义。

输入参数：
- input_question_key: 问题列名
- input_db_id_key: 数据库ID列名
- output_prompt_key: 输出prompt列名

输出参数：
- output_prompt_key: 生成的prompt

## 导入与源码

```python
from dataflow.operators.text2sql.generate.text2sql_prompt_generator import Text2SQLPromptGenerator
```

源码：`dataflow/operators/text2sql/generate/text2sql_prompt_generator.py:17`；SHA-256：`8bdd0bd53d7b5dee4e6f8149ee874a196365e8b12d3cc1154f4689be37f91fad`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
Text2SQLPromptGenerator(database_manager: DatabaseManager, prompt_template: Union[Text2SQLPromptGeneratorPrompt, Text2VecSQLPromptGeneratorPrompt, DIYPromptABC]=None)
run(storage: DataFlowStorage, input_question_key: str='question', input_db_id_key: str='db_id', input_evidence_key: str='evidence', output_prompt_key: str='prompt')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_question_key` | `'question'` |
| `input_db_id_key` | `'db_id'` |
| `input_evidence_key` | `'evidence'` |
| `output_prompt_key` | `'prompt'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_prompt_key]`

## Prompt / 装饰器约束

```python
prompt_restrict(Text2SQLPromptGeneratorPrompt, Text2VecSQLPromptGeneratorPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`, `tqdm`。
