# ReasoningDifficultyDatasetEvaluator

[返回领域目录](index.md) · 评估与分类 / 数学与通用推理

该算子用于统计数据集中的难度信息，计算不同难度级别的样本数量分布。它统计每个难度级别的样本数量，并返回难度分布的统计结果。
输入参数：
- input_diffulty_key：难度分数字段名，默认为'difficulty_score'
输出参数：
- 返回包含难度统计信息的字典，难度级别作为键，值为该难度级别的样本数量

## 导入与源码

```python
from dataflow.operators.reasoning.eval.reasoning_difficulty_dataset_evaluator import ReasoningDifficultyDatasetEvaluator
```

源码：`dataflow/operators/reasoning/eval/reasoning_difficulty_dataset_evaluator.py:9`；SHA-256：`e72f98028d402c70ec76a98cbbae2039514b775a25b917e5709511dd548b2c4f`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
ReasoningDifficultyDatasetEvaluator()
run(storage: DataFlowStorage, input_diffulty_key: str='difficulty_score')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_diffulty_key` | `'difficulty_score'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `{}`
- `category_info`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
