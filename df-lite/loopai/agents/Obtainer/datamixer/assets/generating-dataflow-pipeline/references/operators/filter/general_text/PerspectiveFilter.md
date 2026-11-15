# PerspectiveFilter

[返回领域目录](index.md) · 过滤与选样 / 通用文本质量与清洗

基于PerspectiveScorer打分器的得分对数据进行过滤使用Perspective API评估文本的毒性，返回毒性概率，得分越高表明文本毒性越高。
输入参数：
- min_score：最小毒性得分阈值
- max_score：最大毒性得分阈值
输出参数：
- 过滤后的DataFrame，仅保留毒性得分在指定范围内的文本
- 返回包含毒性得分字段名的列表

## 导入与源码

```python
from dataflow.operators.general_text.filter.perspective_filter import PerspectiveFilter
```

源码：`dataflow/operators/general_text/filter/perspective_filter.py:10`；SHA-256：`d4829b34ed9d53203ea6018b711b3157488588caeaa2d2af2c27e466c6b8939d`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
PerspectiveFilter(min_score: float=0.0, max_score: float=0.5)
run(storage: DataFlowStorage, input_key: str, output_key: str='PerspectiveScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'PerspectiveScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`。
