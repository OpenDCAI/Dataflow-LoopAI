# ConsistentChatGenerator

[返回领域目录](index.md) · 生成与构造 / 对话与函数调用

根据预置主题和人类意图，两阶段从0合成多轮对话格式数据（合成数量大于9000时建议增加标签数量）。
输入参数：
- llm_serving：LLM服务对象，需实现LLMServingABC接口
- num_dialogs_per_intent：每个意图生成的对话数量，默认20
- num_turns_per_dialog：每个对话的轮次数量，默认6
- temperature：生成温度，控制输出随机性，默认0.9
- prompt_template：提示词模板对象，用于定义提示结构
输出参数：
- 包含category和conversation字段的DataFrame，其中conversation为多轮对话列表

## 导入与源码

```python
from dataflow.operators.conversations.generate.consistent_chat_generator import ConsistentChatGenerator
```

源码：`dataflow/operators/conversations/generate/consistent_chat_generator.py:18`；SHA-256：`e88c5fa8c52d2028a401d9df33f27f7a1ac04a8b43258e807db8079f7ff94aa5`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
ConsistentChatGenerator(llm_serving: LLMServingABC=None, num_dialogs_per_intent=20, num_turns_per_dialog=6, temperature=0.9, prompt_template: Union[ConsistentChatPrompt, DIYPromptABC]=None)
run(storage: DataFlowStorage)
```

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `df`

## Prompt / 装饰器约束

```python
prompt_restrict(ConsistentChatPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
