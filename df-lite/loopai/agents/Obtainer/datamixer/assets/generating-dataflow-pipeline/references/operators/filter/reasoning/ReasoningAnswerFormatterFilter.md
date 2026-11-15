# ReasoningAnswerFormatterFilter

[返回领域目录](index.md) · 过滤与选样 / 数学与通用推理

该算子用于检查答案格式是否符合规范，主要验证数学答案是否包含正确的\boxed{}标记。

输入参数：
- input_key：输入字段名
- result_key：结果字段名

输出参数：
- 通过格式检查返回1，否则返回0

## 导入与源码

```python
from dataflow.operators.reasoning.filter.reasoning_answer_formatter_filter import ReasoningAnswerFormatterFilter
```

源码：`dataflow/operators/reasoning/filter/reasoning_answer_formatter_filter.py:10`；SHA-256：`36c2274846b8301339e9ae93767835cffb2d9eeab0aa5ef1f7b03942992871d9`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
ReasoningAnswerFormatterFilter()
run(storage: DataFlowStorage, input_key: str='generated_cot') -> list
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'generated_cot'` |

## 执行与返回

Execute the answer format filter process

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.input_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`, `pandas`。
