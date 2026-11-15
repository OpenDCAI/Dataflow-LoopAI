# DeitaQualityFilter

[返回领域目录](index.md) · 过滤与选样 / 指令微调数据

基于DeitaQualityScorer打分器的得分对数据进行过滤。使用基于Llama模型的Deita指令质量评估器，评估指令的质量高低。

初始化参数：
- min_score: 最低分数阈值，默认为2.5
- max_score: 最高分数阈值，默认为10000.0
- device: 运行设备，默认为'cuda'
- model_cache_dir: 模型缓存目录，默认为'./dataflow_cache'
- max_length: 最大序列长度，默认为512

运行参数：
- input_instruction_key: 输入指令字段名，默认为'instruction'
- input_output_key: 输入输出字段名，默认为'output'
- output_key: 输出分数字段名，默认为'DeitaQualityScore'

评分标准：1-6分，分数越高表示指令质量越高
过滤逻辑：保留分数在[min_score, max_score]范围内的数据

## 导入与源码

```python
from dataflow.operators.text_sft.filter.deita_quality_filter import DeitaQualityFilter
```

源码：`dataflow/operators/text_sft/filter/deita_quality_filter.py:9`；SHA-256：`5629ec464b054525fe087f7e4a16808e36535a9c644224175fc6477264f1d07d`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
DeitaQualityFilter(min_score=2.5, max_score=10000.0, device='cuda', model_cache_dir='./dataflow_cache', max_length=512)
run(storage: DataFlowStorage, input_instruction_key: str='instruction', input_output_key: str='output', output_key: str='DeitaQualityScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_instruction_key` | `'instruction'` |
| `input_output_key` | `'output'` |
| `output_key` | `'DeitaQualityScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`。
