# BertSampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 通用文本质量与清洗

使用BERTScore评估生成文本与参考文本的相似度，基于上下文嵌入计算P/R/F1分数。
输入参数：
- lang：语言类型，默认为'en'
- model_cache_dir：模型缓存目录，默认为'./dataflow_cache'
- input_key：生成文本字段名
- reference_key：参考文本字段名
- output_key：输出得分字段名，默认为'BertScore'
输出参数：
- 包含F1相似度得分的DataFrame

## 导入与源码

```python
from dataflow.operators.general_text.eval.bert_sample_evaluator import BertSampleEvaluator
```

源码：`dataflow/operators/general_text/eval/bert_sample_evaluator.py:8`；SHA-256：`c659736eca806f634cd4e363c9109058c20b1a242cc12faa300ae47f2395d558`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
BertSampleEvaluator(lang='en', model_cache_dir='./dataflow_cache')
run(storage: DataFlowStorage, input_key: str, input_reference_key: str, output_key: str='BertScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `input_reference_key` | 必填 |
| `output_key` | `'BertScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`evaluate`。
