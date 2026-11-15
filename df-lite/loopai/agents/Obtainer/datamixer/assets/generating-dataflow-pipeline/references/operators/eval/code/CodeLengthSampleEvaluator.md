# CodeLengthSampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 代码

基于代码长度特征评估代码样本，分析总行数、平均行长和最大行长。

评估指标：
- CodeLengthTotalLines: 总行数
- CodeLengthAvgLineLength: 平均行长
- CodeLengthMaxLineLength: 最大行长
- CodeLengthScore: 综合长度得分 (0-1，1表示通过所有长度检查)

输入要求：需要包含'lines'和'language'列

输出参数：
- CodeLengthTotalLines: 总行数
- CodeLengthAvgLineLength: 平均行长
- CodeLengthMaxLineLength: 最大行长
- CodeLengthScore: 综合长度得分

## 导入与源码

```python
from dataflow.operators.code.eval.code_length_sample_evaluator import CodeLengthSampleEvaluator
```

源码：`dataflow/operators/code/eval/code_length_sample_evaluator.py:11`；SHA-256：`86cd0ee551099f2d5c94b6b4f0b9e56604f149966873fd71b17c5676e4ecfa93`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
CodeLengthSampleEvaluator()
run(storage: DataFlowStorage, input_key: str)
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |

## 执行与返回

Execute length evaluation operation.

Args:
    storage: Data storage object
    input_key: Key name for input data

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`, `tqdm`。
