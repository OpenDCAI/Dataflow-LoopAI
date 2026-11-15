# AgenticRAGDepthQAGenerator

[返回领域目录](index.md) · 生成与构造 / 文档证据与多跳 RAG

该算子以已有问答生成更深度的问题。

输入参数：
- input_key: 输入字段名（默认值："question"）
- output_key: 输出字段名（默认值："depth_question"）

## 导入与源码

```python
from dataflow.operators.agentic_rag.generate.agenticrag_depth_qa_generator import AgenticRAGDepthQAGenerator
```

源码：`dataflow/operators/agentic_rag/generate/agenticrag_depth_qa_generator.py:28`；SHA-256：`d29f1e0aa9c38628ee4c05c659fc8452ed5e2dc9ad0842b3a6e9b3568d93ad4f`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
AgenticRAGDepthQAGenerator(llm_serving: LLMServingABC=None, n_rounds: int=2)
run(storage: DataFlowStorage, input_key: str='question', output_key: str='depth_question')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'question'` |
| `output_key` | `'depth_question'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[f'new_identifier_{i}' for i in range(1, self.n_rounds + 1)] + [f'relation_{i}' for i in range(1, self.n_rounds + 1)] + [f'{output_key}_{i}' for i in range(1, self.n_rounds + 1)]`

## Prompt / 装饰器约束

```python
prompt_restrict(DepthQAGeneratorGetIdentifierPrompt, DepthQAGeneratorBackwardTaskPrompt, DepthQAGeneratorSupersetCheckPrompt, DepthQAGeneratorQuestionPrompt, DepthQAGeneratorAnswerPrompt, DepthQAGeneratorRecallScorePrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
