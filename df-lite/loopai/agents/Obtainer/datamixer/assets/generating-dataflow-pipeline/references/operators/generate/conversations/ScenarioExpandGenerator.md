# ScenarioExpandGenerator

[返回领域目录](index.md) · 生成与构造 / 对话与函数调用

基于原始场景生成新的替代场景，使用LLM服务重写或改写原有场景内容。
输入参数：
- llm_serving：LLM服务对象，需实现LLMServingABC接口
- input_scenario_key：原始场景字段名
- output_key：生成的新场景字段名，默认'modified_scenario'
输出参数：
- 包含生成新场景的DataFrame
- 包含输出字段名的列表

## 导入与源码

```python
from dataflow.operators.conversations.generate.func_call_generators import ScenarioExpandGenerator
```

源码：`dataflow/operators/conversations/generate/func_call_generators.py:83`；SHA-256：`e5f5c7c53c72bbbf8f7907f3b0ba6a1d00dffb6dd7bad047b413a05a212e95fc`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
ScenarioExpandGenerator(llm_serving: LLMServingABC)
run(storage: DataFlowStorage, input_scenario_key: str, output_key: str='modified_scenario')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_scenario_key` | 必填 |
| `output_key` | `'modified_scenario'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## Prompt / 装饰器约束

```python
prompt_restrict(ExpandScenarioPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`, `pandas`, `tqdm`。
