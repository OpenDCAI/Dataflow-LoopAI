# CapitalWordsFilter

[返回领域目录](index.md) · 过滤与选样 / 通用文本质量与清洗

该算子用于检查文本中大写单词的比率是否超过阈值，支持可选的分词器进行单词识别。
初始化参数：
- threshold：大写单词比率阈值，默认为0.2
- use_tokenizer：是否使用NLTK分词器，默认为False
运行参数：
- storage：DataFlowStorage对象
- input_key：输入文本字段名
- output_key：输出标签字段名，默认为'capital_words_filter'
返回值：
- 包含output_key的列表

## 导入与源码

```python
from dataflow.operators.general_text.filter.rule_based_filter import CapitalWordsFilter
```

源码：`dataflow/operators/general_text/filter/rule_based_filter.py:1066`；SHA-256：`ca08cf53e29e680f67beb267f239552114a69484f2c4d4465fda2f34290cea3e`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
CapitalWordsFilter(threshold: float=0.2, use_tokenizer: bool=False)
run(storage: DataFlowStorage, input_key: str, output_key: str='capital_words_filter')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'capital_words_filter'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`nltk`, `numpy`, `tqdm`。
