# NgramFilter

[返回领域目录](index.md) · 过滤与选样 / 通用文本质量与清洗

基于NgramScorer打分器的得分对数据进行过滤。计算文本中n-gram的重复比例，得分越高表示重复比例越低，文本冗余度越小。
输入参数：
- min_score：最小n-gram得分阈值
- max_score：最大n-gram得分阈值
- ngrams：n-gram的n值
- language：处理语言；'zh' 使用字粒度切分，'en' 使用空格分词，'auto' 根据每条文本是否包含汉字自动选择
输出参数：
- 过滤后的DataFrame，仅保留n-gram得分在指定范围内的文本
- 返回包含n-gram得分字段名的列表

## 导入与源码

```python
from dataflow.operators.general_text.filter.ngram_filter import NgramFilter
```

源码：`dataflow/operators/general_text/filter/ngram_filter.py:9`；SHA-256：`b4a6ebc412df3166a449d0b4cf69ca6b98c3796819a73059451e8e38facefba6`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
NgramFilter(min_score=0.8, max_score=1, ngrams=5, language: Literal['zh', 'en', 'auto']='en')
run(storage: DataFlowStorage, input_key: str, output_key: str='NgramScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'NgramScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`
