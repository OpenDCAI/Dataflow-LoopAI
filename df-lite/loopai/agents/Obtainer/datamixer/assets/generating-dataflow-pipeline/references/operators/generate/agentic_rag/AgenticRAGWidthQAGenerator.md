# AgenticRAGWidthQAGenerator

[返回领域目录](index.md) · 生成与构造 / 文档证据与多跳 RAG

该算子用于结合两个问答，生成新的问题。

输入参数：
- input_question_key: 输入问题字段名（默认值："question"）
- input_identifier_key: 输入标识符字段名（默认值："identifier"）
- input_answer_key: 输入答案字段名（默认值："answer"）
- output_question_key: 输出问题字段名（默认值："generated_width_task"）

## 导入与源码

```python
from dataflow.operators.agentic_rag.generate.agenticrag_width_qa_generator import AgenticRAGWidthQAGenerator
```

源码：`dataflow/operators/agentic_rag/generate/agenticrag_width_qa_generator.py:26`；SHA-256：`3835f8b8a33eef7f6eabe8a9871dc30d02631e9cb9e112a5cb7f0d19b2fa04fc`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
AgenticRAGWidthQAGenerator(llm_serving: LLMServingABC=None)
run(storage: DataFlowStorage, input_question_key: str='question', input_identifier_key: str='identifier', input_answer_key: str='answer', output_question_key: str='generated_width_task')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_question_key` | `'question'` |
| `input_identifier_key` | `'identifier'` |
| `input_answer_key` | `'answer'` |
| `output_question_key` | `'generated_width_task'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `None`

## Prompt / 装饰器约束

```python
prompt_restrict(WidthQAGeneratorMergePrompt, WidthQAGeneratorOriginCheckPrompt, WidthQAGeneratorQuestionVerifyPrompt, WidthQAGeneratorAnswerPrompt, WidthQAGeneratorRecallScorePrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
