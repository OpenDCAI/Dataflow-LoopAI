# PerspectiveSampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 通用文本质量与清洗

使用Perspective API评估文本的毒性，返回毒性概率，得分越高表明文本毒性越高。
输入参数：
- serving：Perspective API服务对象
- input_key：输入文本字段名
- output_key：输出得分字段名，默认'PerspectiveScore'
输出参数：
- 包含毒性评估得分的DataFrame

## 导入与源码

```python
from dataflow.operators.general_text.eval.perspective_sample_evaluator import PerspectiveSampleEvaluator
```

源码：`dataflow/operators/general_text/eval/perspective_sample_evaluator.py:11`；SHA-256：`4e7ab47358dc9a5bf06d0a796e09a94ff6c42cc9aacfdd00b3e94a85a33fe749`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
PerspectiveSampleEvaluator(serving: PerspectiveAPIServing=None)
run(storage: DataFlowStorage, input_key: str, output_key: str='PerspectiveScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'PerspectiveScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`googleapiclient`, `pandas`。
