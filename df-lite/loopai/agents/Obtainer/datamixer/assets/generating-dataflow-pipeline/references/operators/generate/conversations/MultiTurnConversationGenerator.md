# MultiTurnConversationGenerator

[返回领域目录](index.md) · 生成与构造 / 对话与函数调用

根据组合任务及其子任务函数，使用LLM服务模拟多轮对话过程，由User、Assistant和Tool三个Agent协同生成完整的对话数据。
输入参数：
- llm_serving：LLM服务对象，需实现LLMServingABC接口
- input_task_key：任务字段名（组合任务）
- input_sub_tasks_keys：子任务字段名列表
- input_functions_key：子任务函数字段名
- output_conversations_key：输出对话字段名，默认'conversations'
输出参数：
- 包含已完成的多轮对话记录的DataFrame
- 输出字段名（对话字段名）

## 导入与源码

```python
from dataflow.operators.conversations.generate.func_call_generators import MultiTurnConversationGenerator
```

源码：`dataflow/operators/conversations/generate/func_call_generators.py:418`；SHA-256：`e5f5c7c53c72bbbf8f7907f3b0ba6a1d00dffb6dd7bad047b413a05a212e95fc`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
MultiTurnConversationGenerator(llm_serving: LLMServingABC)
run(storage: DataFlowStorage, input_task_key: str, input_sub_tasks_keys: list[str], input_functions_key: list[str], output_conversations_key: str='conversations')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_task_key` | 必填 |
| `input_sub_tasks_keys` | 必填 |
| `input_functions_key` | 必填 |
| `output_conversations_key` | `'conversations'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `self.output_key`

## Prompt / 装饰器约束

```python
prompt_restrict(ConversationUserPrompt, ConversationAssistantPrompt, ConversationToolPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`, `pandas`, `tqdm`。
