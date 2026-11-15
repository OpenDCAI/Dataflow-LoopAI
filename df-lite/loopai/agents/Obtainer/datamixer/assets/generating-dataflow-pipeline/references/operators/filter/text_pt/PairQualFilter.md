# PairQualFilter

[返回领域目录](index.md) · 过滤与选样 / 预训练文本

基于PairQualScorer打分器的得分对数据进行过滤。基于BGE模型，使用GPT对文本成对比较打分后训练而成的双语文本质量评分器，得分越高表示质量越高。
输入参数：
- min_score：最小质量得分阈值
- max_score：最大质量得分阈值
- model_cache_dir：模型缓存目录路径
- lang：文本语言类型
输出参数：
- 过滤后的DataFrame，仅保留质量得分在指定范围内的文本
- 返回包含质量得分字段名的列表

## 导入与源码

```python
from dataflow.operators.text_pt.filter.pair_qual_filter import PairQualFilter
```

源码：`dataflow/operators/text_pt/filter/pair_qual_filter.py:9`；SHA-256：`a5a1b7bb866dd6ec3061533435ee66926ab697ec2d2353ce2acf34c35b64cbdb`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
PairQualFilter(min_score=0, max_score=10000, model_cache_dir='./dataflow_cache', lang='en')
run(storage: DataFlowStorage, input_key: str, output_key: str='PairQualScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'PairQualScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`。
