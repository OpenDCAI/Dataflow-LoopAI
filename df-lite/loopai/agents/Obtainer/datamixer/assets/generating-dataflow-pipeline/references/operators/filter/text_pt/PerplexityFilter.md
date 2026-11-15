# PerplexityFilter

[返回领域目录](index.md) · 过滤与选样 / 预训练文本

基于PerplexityScorer打分器的得分对数据进行过滤。基于Huggingface模型计算文本的困惑度，困惑度越低，文本的流畅性和可理解性越高。
输入参数：
- min_score：最小困惑度阈值
- max_score：最大困惑度阈值
- model_name：Huggingface模型路径或名称
- device：模型运行设备
输出参数：
- 过滤后的DataFrame，仅保留困惑度在指定范围内的文本
- 返回包含困惑度得分字段名的列表

## 导入与源码

```python
from dataflow.operators.text_pt.filter.perplexity_filter import PerplexityFilter
```

源码：`dataflow/operators/text_pt/filter/perplexity_filter.py:9`；SHA-256：`aed01c89be2deedd0b708e30b53dfcee0102d2e6781d1a64f2c9cbe388289199`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
PerplexityFilter(min_score: float=10.0, max_score: float=500.0, model_name: str='gpt2', device='cuda')
run(storage: DataFlowStorage, input_key: str, output_key: str='PerplexityScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'PerplexityScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`。
