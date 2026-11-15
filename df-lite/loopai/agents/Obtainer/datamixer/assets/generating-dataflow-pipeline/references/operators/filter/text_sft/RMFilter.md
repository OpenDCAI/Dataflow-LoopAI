# RMFilter

[返回领域目录](index.md) · 过滤与选样 / 指令微调数据

基于RMScorer打分器的得分对数据进行过滤。使用基于人类偏好数据训练的奖励模型对文本质量进行评分，高分代表质量较高。
奖励模型能够评估文本的相关性、有用性、无害性等人类偏好指标，可用于筛选符合人类价值观的高质量文本。
输入参数：
- min_score：保留样本的最小奖励分数阈值，默认为0.2
- max_score：保留样本的最大奖励分数阈值，默认为0.8
- device：模型运行设备，默认为'cuda'
- model_cache_dir：模型缓存目录，默认为'./dataflow_cache'
- input_instruction_key：指令字段名，默认为'instruction'
- input_output_key：输出字段名，默认为'output'
输出参数：
- 过滤后的DataFrame，仅保留奖励分数在[min_score, max_score]范围内的样本
- 返回包含奖励分数字段名的列表，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.text_sft.filter.rm_filter import RMFilter
```

源码：`dataflow/operators/text_sft/filter/rm_filter.py:9`；SHA-256：`070c85e87ed5502ddbb98c7eb660bea4fabb40729b81553c518240f37498ae7a`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
RMFilter(min_score: float=0.2, max_score: float=0.8, device='cuda', model_cache_dir='./dataflow_cache')
run(storage: DataFlowStorage, input_instruction_key: str='instruction', input_output_key: str='output', output_key: str='RMScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_instruction_key` | `'instruction'` |
| `input_output_key` | `'output'` |
| `output_key` | `'RMScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`。
