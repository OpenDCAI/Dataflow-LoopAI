# NgramSampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 通用文本质量与清洗

计算文本中n-gram的重复比例，评估文本冗余度。
支持中文（字级别）和英文（词级别）模式。
初始化参数：
- ngrams: n-gram长度，默认为5
- language: 处理语言；'zh' 使用字粒度切分，'en' 使用空格分词，'auto' 根据每条文本是否包含汉字自动选择，默认为 'en'
输出参数：
- NgramScore: n-gram重复比例得分（0到1之间，得分越高表示重复比例越低）

## 导入与源码

```python
from dataflow.operators.general_text.eval.ngram_sample_evaluator import NgramSampleEvaluator
```

源码：`dataflow/operators/general_text/eval/ngram_sample_evaluator.py:16`；SHA-256：`909a48aced724049167e3d53bfa1f6b275af50fd62fb873db7b0fc89eba04b7d`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
NgramSampleEvaluator(ngrams: int=5, language: Literal['zh', 'en', 'auto']='en')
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

- 未显式返回值。

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`, `tqdm`。
