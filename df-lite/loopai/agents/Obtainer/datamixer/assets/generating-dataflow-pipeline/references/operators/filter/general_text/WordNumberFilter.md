# WordNumberFilter

[返回领域目录](index.md) · 过滤与选样 / 通用文本质量与清洗

该算子用于过滤单词数量不在指定范围内的文本，通过空格分割计算单词数量。
输入参数：
- input_key：输入文本字段名，默认为'text'
- min_words：最小单词数量阈值，默认为5
- max_words：最大单词数量阈值，默认为100
输出参数：
- 过滤后的DataFrame，仅保留单词数量在指定范围内的文本行
- 返回包含输入字段名的列表，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.general_text.filter.word_number_filter import WordNumberFilter
```

源码：`dataflow/operators/general_text/filter/word_number_filter.py:9`；SHA-256：`0063cd5fcc4f59b61433a9724dfbd94677dee9f0f83c3d11b316c58c99af48e1`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
WordNumberFilter(min_words: int=20, max_words: int=100000)
run(storage: DataFlowStorage, input_key: str, output_key: str='word_number_filter_label')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'word_number_filter_label'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`, `tqdm`。
