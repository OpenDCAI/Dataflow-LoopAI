# ScenarioExtractGenerator

[返回领域目录](index.md) · 生成与构造 / 对话与函数调用

从对话内容中提取场景信息，使用LLM服务分析对话并生成场景描述。
输入参数：
- llm_serving：LLM服务对象，需实现LLMServingABC接口
- input_chat_key：对话内容字段名
- output_key：输出场景字段名，默认'scenario'
输出参数：
- 包含提取场景信息的DataFrame
- 包含输出字段名的列表

## 导入与源码

```python
from dataflow.operators.conversations.generate.func_call_generators import ScenarioExtractGenerator
```

源码：`dataflow/operators/conversations/generate/func_call_generators.py:27`；SHA-256：`e5f5c7c53c72bbbf8f7907f3b0ba6a1d00dffb6dd7bad047b413a05a212e95fc`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
ScenarioExtractGenerator(llm_serving: LLMServingABC)
run(storage: DataFlowStorage, input_chat_key: str, output_key: str='scenario')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_chat_key` | 必填 |
| `output_key` | `'scenario'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## Prompt / 装饰器约束

```python
prompt_restrict(ExtractScenarioPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`, `pandas`, `tqdm`。
