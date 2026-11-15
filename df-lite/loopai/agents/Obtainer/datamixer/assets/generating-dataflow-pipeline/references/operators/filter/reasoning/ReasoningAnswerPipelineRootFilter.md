# ReasoningAnswerPipelineRootFilter

[返回领域目录](index.md) · 过滤与选样 / 数学与通用推理

该算子根据样本是否具有 Ground Truth 添加答案分支标记，并尝试从答案字段中提取缺失的 Ground Truth。

输入参数：
- input_answer_key：答案字段名，默认为'output'
- input_gt_key：Ground Truth 字段名，默认为'golden_answer'
- output_branch_key：分支标记字段名，默认为'answer_branch'

输出行为：
- Ground Truth 存在时标记为'with_gt'
- Ground Truth 缺失时标记为'without_gt'
- 保留全部样本，并通过一次写入传递给下一步骤

## 导入与源码

```python
from dataflow.operators.reasoning.filter.reasoning_answer_pipeline_root_filter import ReasoningAnswerPipelineRootFilter
```

源码：`dataflow/operators/reasoning/filter/reasoning_answer_pipeline_root_filter.py:10`；SHA-256：`fdceee1837a8b9297b71d09baa2f3cb42274013cb13c97bd8270f099ea034796`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
ReasoningAnswerPipelineRootFilter()
run(storage: DataFlowStorage, input_answer_key: str='output', input_gt_key: str='golden_answer', output_branch_key: str='answer_branch') -> list[str]
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_answer_key` | `'output'` |
| `input_gt_key` | `'golden_answer'` |
| `output_branch_key` | `'answer_branch'` |

## 执行与返回

Annotate rows according to whether a ground-truth answer exists.

The current DataFlow storage contract is linear: one operator step writes
one downstream dataset. Therefore this operator records the routing result
in ``output_branch_key`` and performs exactly one storage write.

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[input_gt_key, output_branch_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
