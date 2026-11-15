# QuratingFilter

[返回领域目录](index.md) · 过滤与选样 / 预训练文本

基于QuratingScorer打分器的得分对数据进行过滤。通过Qurating模型从四个维度评估文本质量：写作风格、所需专业知识、事实与 trivia 内容、教育价值。
每个维度评分范围为0-9分，综合判断文本质量，可用于筛选高质量教育类或知识类内容。
输入参数：
- min_scores：各维度保留样本的最小分数阈值，默认为{'writing_style':0,'required_expertise':0,'facts_and_trivia':0,'educational_value':0}
- max_scores：各维度保留样本的最大分数阈值，默认为{'writing_style':9,'required_expertise':9,'facts_and_trivia':9,'educational_value':9}
- map_batch_size：映射批次大小，默认为512
- num_workers：数据加载工作进程数，默认为1
- device_batch_size：设备批次大小，默认为16
- device：模型运行设备，默认为'cuda'
- labels：评估维度列表，默认为['writing_style', 'required_expertise', 'facts_and_trivia', 'educational_value']
- model_cache_dir：模型缓存目录，默认为'./dataflow_cache'
输出参数：
- 过滤后的DataFrame，仅保留所有维度分数均在对应阈值范围内的样本
- 返回包含各维度过滤结果字段名的列表，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.text_pt.filter.qurating_filter import QuratingFilter
```

源码：`dataflow/operators/text_pt/filter/qurating_filter.py:9`；SHA-256：`95ed07e00a94f18e66ee89eaa6bc627065b960f5c894ff34b16d6e2211df599c`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
QuratingFilter(min_scores: dict={'writing_style': 0, 'required_expertise': 0, 'facts_and_trivia': 0, 'educational_value': 0}, max_scores: dict={'writing_style': 9, 'required_expertise': 9, 'facts_and_trivia': 9, 'educational_value': 9}, map_batch_size: int=512, num_workers: int=1, device_batch_size: int=16, device: str='cuda', labels: list=['writing_style', 'required_expertise', 'facts_and_trivia', 'educational_value'], model_cache_dir: str='./dataflow_cache')
run(storage: DataFlowStorage, input_key: str)
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `result`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`。
