# ReasoningAnswerGroundTruthFilter

[返回领域目录](index.md) · 过滤与选样 / 数学与通用推理

该算子用于对比预测答案与标准答案的匹配度，支持精确匹配和数学验证两种方式。

输入参数：
- input_test_answer_key：预测答案字段名
- input_gt_answer_key：标准答案字段名
- compare_method：比较方法（exact/math_verify）

输出参数：
- 匹配成功返回1，否则返回0

## 导入与源码

```python
from dataflow.operators.reasoning.filter.reasoning_answer_groundtruth_filter import ReasoningAnswerGroundTruthFilter
```

源码：`dataflow/operators/reasoning/filter/reasoning_answer_groundtruth_filter.py:11`；SHA-256：`fe5a2650e2a405d8adddae30bbef22173224f7a51f9c2742ec8ead57d45fe29c`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
ReasoningAnswerGroundTruthFilter(compare_method: Literal['math_verify', 'exact']='math_verify')
run(storage: DataFlowStorage, input_test_answer_key: str='generated_cot', input_gt_answer_key: str='golden_answer') -> list
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_test_answer_key` | `'generated_cot'` |
| `input_gt_answer_key` | `'golden_answer'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.test_answer_key, self.gt_answer_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`math_verify`, `pandas`。
