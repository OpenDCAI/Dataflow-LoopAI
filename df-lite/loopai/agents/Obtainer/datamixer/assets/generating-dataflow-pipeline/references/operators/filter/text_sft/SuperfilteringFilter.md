# SuperfilteringFilter

[返回领域目录](index.md) · 过滤与选样 / 指令微调数据

使用Superfiltering评分器过滤掉低质量数据。基于GPT-2模型计算困惑度比值来评估指令跟随难度，比值越低表示指令越容易被模型理解和执行。
适用于筛选适合特定模型能力的指令数据，提高模型训练效率和效果。
输入参数：
- min_score：保留样本的最小分数阈值，默认为0.0
- max_score：保留样本的最大分数阈值，默认为1.0
- device：模型运行设备，默认为'cuda'
- model_cache_dir：模型缓存目录，默认为'./dataflow_cache'
- max_length：文本最大长度，默认为512
- input_instruction_key：指令字段名，默认为'instruction'
- input_input_key：输入字段名，默认为'input'
- input_output_key：输出字段名，默认为'output'
- output_key：过滤结果分数字段名，默认为'SuperfilteringScore'
输出参数：
- 过滤后的DataFrame，仅保留分数在[min_score, max_score]范围内的样本
- 返回包含过滤结果分数字段名的列表，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.text_sft.filter.superfiltering_filter import SuperfilteringFilter
```

源码：`dataflow/operators/text_sft/filter/superfiltering_filter.py:9`；SHA-256：`24b7387f46fa40a13b305d6af4d3c4d933b983c249ca2197f9fedeb4b08f23c6`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
SuperfilteringFilter(min_score=0.0, max_score=1.0, device='cuda', model_cache_dir='./dataflow_cache', max_length=512)
run(storage: DataFlowStorage, input_instruction_key: str='instruction', input_input_key: str='input', input_output_key: str='output', output_key: str='SuperfilteringScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_instruction_key` | `'instruction'` |
| `input_input_key` | `'input'` |
| `input_output_key` | `'output'` |
| `output_key` | `'SuperfilteringScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`。
