# ReasoningTokenDatasetEvaluator

[返回领域目录](index.md) · 评估与分类 / 数学与通用推理

该算子用于统计数据集中问题和回答的token信息，包括token数量的最小值、最大值、平均值和中位数等统计指标。它使用指定的tokenizer对文本进行编码，并计算token长度的分布情况。
输入参数：
- input_question_key：问题文本字段名
- input_answer_key：回答文本字段名
- model_name_or_path：tokenizer模型名称或路径
输出参数：
- 返回包含token统计信息的字典，包括问题和回答的token数量的零值计数、最小值、最大值、平均值和中位数

## 导入与源码

```python
from dataflow.operators.reasoning.eval.reasoning_token_dataset_evaluator import ReasoningTokenDatasetEvaluator
```

源码：`dataflow/operators/reasoning/eval/reasoning_token_dataset_evaluator.py:9`；SHA-256：`6a7a4738309cf10ad80fb3bf93ba556f818071dc83867ac15a33362e05d11282`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
ReasoningTokenDatasetEvaluator(model_name_or_path: str)
run(storage: DataFlowStorage, input_question_key: str, input_answer_key: str)
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_question_key` | 必填 |
| `input_answer_key` | 必填 |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `{}`
- `token_info`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`, `transformers`。
