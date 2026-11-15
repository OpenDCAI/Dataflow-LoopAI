# PresidioSampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 通用文本质量与清洗

使用Microsoft Presidio模型识别文本中的个人身份信息(PII)，返回检测到的PII实体数量。支持多种实体类型如姓名、邮箱、电话号码等，基于dslim/bert-base-NER模型实现。适用于评估文本的隐私安全风险。
输入参数：
- text: 待检测的文本字符串
- lang: 语言类型，默认为'en'
输出参数：
- int: 检测到的PII实体数量

## 导入与源码

```python
from dataflow.operators.general_text.eval.presidio_sample_evaluator import PresidioSampleEvaluator
```

源码：`dataflow/operators/general_text/eval/presidio_sample_evaluator.py:12`；SHA-256：`e88dc4f38c82d6af12d0d8ff15514028c18126d2fbc40c79fc3d3e4946ffd706`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
PresidioSampleEvaluator(device='cuda', lang='en', model_cache_dir='./dataflow_cache')
run(storage: DataFlowStorage, input_key: str, output_key: str='PresidioScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'PresidioScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`presidio_analyzer`, `transformers`。
