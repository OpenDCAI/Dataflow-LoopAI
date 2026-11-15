# LexicalDiversityFilter

[返回领域目录](index.md) · 过滤与选样 / 通用文本质量与清洗

基于LexicalDiversityScorer打分器的得分对数据进行过滤。使用MTLD（移动平均类型-令牌比）和HDD（超几何分布多样性）两种方法计算词汇多样性，高分代表更丰富的词汇使用。
输入参数：
- min_scores：各指标的最小阈值字典，包含'mtld'和'hdd'
- max_scores：各指标的最大阈值字典，包含'mtld'和'hdd'
输出参数：
- 过滤后的DataFrame，仅保留词汇多样性在指定范围内的文本
- 返回包含各指标标签字段名的列表

## 导入与源码

```python
from dataflow.operators.general_text.filter.lexical_diversity_filter import LexicalDiversityFilter
```

源码：`dataflow/operators/general_text/filter/lexical_diversity_filter.py:10`；SHA-256：`5aeb34bdaaaea253e8e63474e35dac501f0023e28e008c0fbe33608e2343abbc`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
LexicalDiversityFilter(min_scores: dict={'mtld': 50, 'hdd': 0.8}, max_scores: dict={'mtld': 99999, 'hdd': 1.0})
run(storage: DataFlowStorage, input_key: str, output_keys=['mtld', 'hdd'])
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_keys` | `['mtld', 'hdd']` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[f'{label}_label' for label in self.output_keys]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`, `pandas`。
