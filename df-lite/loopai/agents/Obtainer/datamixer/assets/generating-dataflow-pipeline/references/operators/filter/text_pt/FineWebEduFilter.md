# FineWebEduFilter

[返回领域目录](index.md) · 过滤与选样 / 预训练文本

基于FineWebEduScorer打分器的得分对数据进行过滤。Fineweb-Edu是一个用于评估文本教育价值的分类器。

初始化参数：
- min_score: 最低分数阈值，默认为2.5
- max_score: 最高分数阈值，默认为10000
- model_cache_dir: 模型缓存目录，默认为'./dataflow_cache'
- device: 运行设备，默认为'cuda'

运行参数：
- input_key: 输入文本字段名
- output_key: 输出分数字段名，默认为'FinewebEduScore'

评分标准：0-5分，分数越高表示文本具有越高的教育价值
过滤逻辑：保留分数在[min_score, max_score]范围内的数据

## 导入与源码

```python
from dataflow.operators.text_pt.filter.fineweb_edu_filter import FineWebEduFilter
```

源码：`dataflow/operators/text_pt/filter/fineweb_edu_filter.py:8`；SHA-256：`b000b25541c1012206a66fbdf887cbc82614c1aefcf5a0ce9b47cce47dc1c8b9`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
FineWebEduFilter(min_score: float=2.5, max_score: float=10000, model_cache_dir: str='./dataflow_cache', device: str='cuda')
run(storage: DataFlowStorage, input_key: str, output_key: str='FinewebEduScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'FinewebEduScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`
