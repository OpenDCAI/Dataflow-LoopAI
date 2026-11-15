# BleuSampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 通用文本质量与清洗

计算BLEU分数评估生成文本与参考文本的n-gram重叠度，支持1-4元语法分析。
输入参数：
- n：最大n-gram长度，默认为4
- eff：参考长度计算方式，可选'shortest'/'average'/'longest'，默认为'average'
- special_reflen：特殊参考长度，默认为None
- input_key：生成文本字段名
- reference_key：参考文本字段名
- output_key：输出得分字段名，默认为'BleuScore'
输出参数：
- 包含BLEU得分的DataFrame

## 导入与源码

```python
from dataflow.operators.general_text.eval.bleu_sample_evaluator import BleuSampleEvaluator
```

源码：`dataflow/operators/general_text/eval/bleu_sample_evaluator.py:9`；SHA-256：`df6052c7fc069aea319bd1b1f9af121908e7f84f352f8b8f3ea5e1350dcd1e5e`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
BleuSampleEvaluator(n=4, eff='average', special_reflen=None)
run(storage: DataFlowStorage, input_key: str, input_reference_key: str, output_key: str='BleuScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `input_reference_key` | 必填 |
| `output_key` | `'BleuScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`tqdm`。
