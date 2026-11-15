# AgenticRAGAtomicTaskGenerator

[返回领域目录](index.md) · 生成与构造 / 文档证据与多跳 RAG

该算子用于为提供的文本内容生成合适的高质量问题与可验证答案。

输入参数：
- input_key: 输入文本内容字段名（默认值："prompts"）
- output_question_key: 输出问题字段名（默认值："question"）
- output_answer_key: 输出答案字段名（默认值："answer"）
- output_refined_answer_key: 输出精炼答案字段名（默认值："refined_answer"）
- output_optional_answer_key: 输出可替代精炼答案字段名（默认值："optional_answer"）
- output_golden_doc_answer_key: 输出黄金文档回答字段名（默认值："golden_doc_answer"）

## 导入与源码

```python
from dataflow.operators.agentic_rag.generate.agenticrag_atomic_task_generator import AgenticRAGAtomicTaskGenerator
```

源码：`dataflow/operators/agentic_rag/generate/agenticrag_atomic_task_generator.py:36`；SHA-256：`208f30b488cedc65d619084ac9f80c76ea48076835df52659f3de7a5f1a074fd`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
AgenticRAGAtomicTaskGenerator(llm_serving: LLMServingABC=None, data_num: int=100, max_per_task: int=10, max_question: int=10)
run(storage: DataFlowStorage, input_key: str='prompts', output_question_key: str='question', output_answer_key: str='answer', output_refined_answer_key: str='refined_answer', output_optional_answer_key: str='optional_answer', output_llm_answer_key: str='llm_answer', output_golden_doc_answer_key: str='golden_doc_answer')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'prompts'` |
| `output_question_key` | `'question'` |
| `output_answer_key` | `'answer'` |
| `output_refined_answer_key` | `'refined_answer'` |
| `output_optional_answer_key` | `'optional_answer'` |
| `output_llm_answer_key` | `'llm_answer'` |
| `output_golden_doc_answer_key` | `'golden_doc_answer'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `None`
- `('identifier', 'candidate_tasks_str', 'llm_score', 'golden_doc_score', self.output_question_key, self.output_answer_key, self.output_refined_answer_key, self.output_optional_answer_key, self.output_llm_answer_key, self.output_golden_doc_answer_key)`

## Prompt / 装饰器约束

```python
prompt_restrict(AtomicTaskGeneratorGetIdentifierPrompt, AtomicTaskGeneratorGetConlcusionPrompt, AtomicTaskGeneratorQuestionPrompt, AtomicTaskGeneratorCleanQAPrompt, AtomicTaskGeneratorAnswerPrompt, AtomicTaskGeneratorRecallScorePrompt, AtomicTaskGeneratorOptionalAnswerPrompt, AtomicTaskGeneratorGoldenDocAnswerPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
