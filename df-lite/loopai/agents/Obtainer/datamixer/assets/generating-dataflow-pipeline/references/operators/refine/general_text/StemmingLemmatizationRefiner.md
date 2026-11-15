# StemmingLemmatizationRefiner

[返回领域目录](index.md) · 清洗与改写 / 通用文本质量与清洗

该算子用于对文本进行词干提取或词形还原处理，将词语转换为其基本形式。
支持两种处理方式：Porter词干提取(stemming)和WordNet词形还原(lemmatization)，可通过参数选择。
输入参数：
- method：处理方法，可选'stemming'或'lemmatization'，默认为'stemming'
运行参数：
- input_key：输入文本字段名
输出参数：
- 处理后的DataFrame，包含词干/词形还原后的文本
- 返回包含输入字段名的列表，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.general_text.refine.stemming_lemmatization_refiner import StemmingLemmatizationRefiner
```

源码：`dataflow/operators/general_text/refine/stemming_lemmatization_refiner.py:10`；SHA-256：`4880ab831f6cc1b0ac4a6fcc3fe6a008bd8e756c591fa111144b2a5524dade72`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
StemmingLemmatizationRefiner(method: str='stemming')
run(storage: DataFlowStorage, input_key: str)
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.input_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`nltk`, `tqdm`。
