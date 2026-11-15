# PromptedRefiner

[返回领域目录](index.md) · 清洗与改写 / 通用文本与 QA / 检索

PromptedRefiner 根据给定的 system_prompt 对指定列的文本进行改写/润色/规范化，并将结果**就地写回**同一列（覆盖原内容）。其做法是对每一行拼接 `system_prompt + raw_content` 作为模型输入，批量生成改写结果。

输入参数：
- llm_serving：LLM 服务对象，需实现 LLMServingABC 接口
- system_prompt：系统提示词，用于描述改写目标与风格（默认 'You are a helpful agent.'）
- input_key：要改写的文本列名（默认 'raw_content'），改写后会覆盖该列

输出参数：
- 覆盖后的 DataFrame（同名列被改写后的文本）
- 无返回值（结果已通过 DataFlowStorage 写出）

备注：
- 该算子**覆盖** input_key 列；若需保留原文，建议先拷贝到新列。
- 期望每行在 input_key 列提供可用文本；空值将不会生成对应输入，如与行数不匹配可能导致赋值报错。

## 导入与源码

```python
from dataflow.operators.core_text.refine.prompted_refiner import PromptedRefiner
```

源码：`dataflow/operators/core_text/refine/prompted_refiner.py:10`；SHA-256：`4cce9b14ab88b68919565a160a6075ef2f88471e008b9dcf9491dd84e7f70e41`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
PromptedRefiner(llm_serving: LLMServingABC, system_prompt: str='You are a helpful agent.')
run(storage: DataFlowStorage, input_key: str='raw_content')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'raw_content'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `None`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
