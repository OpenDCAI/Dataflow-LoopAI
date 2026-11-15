# TextbookFilter

[返回领域目录](index.md) · 过滤与选样 / 预训练文本

基于TextbookScorer打分器的得分对数据进行过滤。使用FastText分类器评估文本的教育价值，判断文本是否适合作为教材内容。
分类器经过训练可识别具有教育意义、结构清晰、知识准确的文本，适用于构建教育类数据集。
输入参数：
- min_score：保留样本的最小教育价值分数阈值，默认为0.99
- max_score：保留样本的最大教育价值分数阈值，默认为1.0
- model_cache_dir：模型缓存目录，默认为'./dataflow_cache'
- input_key：输入文本字段名
- output_key：教育价值分数字段名，默认为'TextbookScore'
输出参数：
- 过滤后的DataFrame，仅保留教育价值分数在[min_score, max_score]范围内的样本
- 返回包含教育价值分数字段名的列表，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.text_pt.filter.text_book_filter import TextbookFilter
```

源码：`dataflow/operators/text_pt/filter/text_book_filter.py:8`；SHA-256：`3ff11d17a3050ccb966322f568511517a34f320fd3923152149e8608f1833964`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
TextbookFilter(min_score=0.99, max_score=1, model_cache_dir: str='./dataflow_cache')
run(storage: DataFlowStorage, input_key: str, output_key: str='TextbookScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'TextbookScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`
