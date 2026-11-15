# CompositionTaskFilter

[返回领域目录](index.md) · 过滤与选样 / 对话与函数调用

根据组合任务及其子任务，使用LLM服务判断组合任务是否具备可行性与完备性，从而进行可运行任务的筛选。
输入参数：
- llm_serving：LLM服务对象，需实现LLMServingABC接口
- input_composition_task_key：组合任务字段名
- input_sub_tasks_keys：子任务字段名列表（如原子任务、并行任务、后继任务等）
- output_key：可运行标签的输出字段名，默认'runable_label'
输出参数：
- 仅包含可运行组合任务的数据DataFrame
- 包含输出字段名的列表（可运行标签字段）

## 导入与源码

```python
from dataflow.operators.conversations.filter.composition_task_filter import CompositionTaskFilter
```

源码：`dataflow/operators/conversations/filter/composition_task_filter.py:17`；SHA-256：`34a648e20cbc742a02d70629d2803a60959b3393a7141e9feff34ff5b2fa3789`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
CompositionTaskFilter(llm_serving: LLMServingABC)
run(storage: DataFlowStorage, input_composition_task_key: str, input_sub_tasks_keys: list[str], output_key: str='runable_label')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_composition_task_key` | 必填 |
| `input_sub_tasks_keys` | 必填 |
| `output_key` | `'runable_label'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## Prompt / 装饰器约束

```python
prompt_restrict(CompositionTaskFilterPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`, `pandas`, `tqdm`。
