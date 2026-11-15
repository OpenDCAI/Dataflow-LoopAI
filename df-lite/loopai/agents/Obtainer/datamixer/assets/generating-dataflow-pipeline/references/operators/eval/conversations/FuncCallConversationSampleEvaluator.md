# FuncCallConversationSampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 对话与函数调用

对对话样本进行打分评估：使用 LLM 服务根据预设评分提示词对每条对话进行评分，并将结果写回数据流。
输入参数：
- llm_serving：LLM 服务对象，需实现 LLMServingABC 接口
- input_conversation_key：DataFrame 中对话内容字段名，默认 'conversations'
- output_score_key：评分结果输出字段名，默认 'score'
处理流程：
- 读取存储中的 DataFrame
- 将每条对话重组为评分提示词并调用 LLM 生成评分（JSON）
- 解析 JSON，提取 'score' 字段写入 DataFrame；解析失败则回退为 0
输出参数：
- 包含评分结果列的 DataFrame
- 包含输出字段名的列表（仅 'score' 或自定义的输出列名）

## 导入与源码

```python
from dataflow.operators.conversations.eval.func_call_conversation_sample_evaluator import FuncCallConversationSampleEvaluator
```

源码：`dataflow/operators/conversations/eval/func_call_conversation_sample_evaluator.py:17`；SHA-256：`db021a68ee24501b8ba975f1fa25026bb5034075089e3161149eb3adb016c38e`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
FuncCallConversationSampleEvaluator(llm_serving: LLMServingABC)
run(storage: DataFlowStorage, input_conversation_key: str='conversations', output_score_key='score')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_conversation_key` | `'conversations'` |
| `output_score_key` | `'score'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_score_key]`

## Prompt / 装饰器约束

```python
prompt_restrict(ConversationEvalPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`, `pandas`, `tqdm`。
