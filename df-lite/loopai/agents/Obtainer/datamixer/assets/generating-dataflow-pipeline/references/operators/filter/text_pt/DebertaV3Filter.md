# DebertaV3Filter

[返回领域目录](index.md) · 过滤与选样 / 预训练文本

基于DebertaV3Scorer打分器的得分对数据进行过滤。使用Nvidia Deberta V3模型的质量分类器评估文本质量。

初始化参数：
- allowed_scores: 允许通过的分数列表，默认为['Medium', 'High']
- model_name: 模型名称，默认为'nvidia/quality-classifier-deberta'
- model_cache_dir: 模型缓存目录，默认为'./dataflow_cache'
- device: 运行设备，默认为'cuda'
- batch_size: 批处理大小，默认为16

运行参数：
- input_key: 输入文本字段名
- output_key: 输出分数字段名，默认为'Debertav3Score'

过滤逻辑：保留分类结果在allowed_scores列表中的数据

## 导入与源码

```python
from dataflow.operators.text_pt.filter.debertav3_filter import DebertaV3Filter
```

源码：`dataflow/operators/text_pt/filter/debertav3_filter.py:9`；SHA-256：`800390820c43402caa83aedec4a05d22f7f13888a5651684d0b0d079660127d4`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
DebertaV3Filter(allowed_scores: list=['Medium', 'High'], model_name='nvidia/quality-classifier-deberta', model_cache_dir='./dataflow_cache', device='cuda', batch_size=16)
run(storage: DataFlowStorage, input_key: str, output_key: str='Debertav3Score')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'Debertav3Score'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`。
