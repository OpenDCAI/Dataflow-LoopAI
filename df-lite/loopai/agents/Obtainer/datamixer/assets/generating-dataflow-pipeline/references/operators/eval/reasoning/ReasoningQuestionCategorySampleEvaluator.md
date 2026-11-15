# ReasoningQuestionCategorySampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 数学与通用推理

该算子用于对用户问题进行多级分类（主分类和子分类）。通过大语言模型对输入问题进行语义分析，输出分类编码结果。

输入参数：
- db_port/db_name/table_name：数据库连接参数（存储模式）
- input_file/output_file：文件路径（文件模式）
- input_key：输入数据中问题字段的键名
- generator_type：模型调用方式（aisuite/request）

输出参数：
- classification_result：包含主分类和子分类的编码结果

## 导入与源码

```python
from dataflow.operators.reasoning.eval.reasoning_question_category_sample_evaluator import ReasoningQuestionCategorySampleEvaluator
```

源码：`dataflow/operators/reasoning/eval/reasoning_question_category_sample_evaluator.py:19`；SHA-256：`27f3f76b5e964043cc9e0953195e89f50bea8b0e098aaacab7fbe34fd5909c95`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
ReasoningQuestionCategorySampleEvaluator(llm_serving: LLMServingABC=None)
run(storage: DataFlowStorage, input_key: str='instruction', output_key: str='question_category') -> None
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'instruction'` |
| `output_key` | `'question_category'` |

## 执行与返回

Run the question category classification process.

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `['primary_category', 'secondary_category']`

## Prompt / 装饰器约束

```python
prompt_restrict(MathQuestionCategoryPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
