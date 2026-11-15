# PIIAnonymizeRefiner

[返回领域目录](index.md) · 清洗与改写 / 通用文本质量与清洗

使用Presidio和BERT-NER模型识别并匿名化文本中的个人身份信息（PII）。支持多种PII类型的检测和匿名化处理。输入参数：
- lang：语言代码，默认为'en'
- device：运行设备，默认为'cuda'
- model_cache_dir：模型缓存目录，默认为'./dataflow_cache'
- model_name：NER模型名称，默认为'dslim/bert-base-NER'
- input_key：输入文本字段名
输出参数：
- 包含匿名化后文本的DataFrame
- 返回输入字段名，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.general_text.refine.pii_anonymize_refiner import PIIAnonymizeRefiner
```

源码：`dataflow/operators/general_text/refine/pii_anonymize_refiner.py:12`；SHA-256：`0bccb27dc828ace8b326c32ddc7da55f5e099ad5a85f7474d898d6f1cd207a6a`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
PIIAnonymizeRefiner(lang='en', device='cuda', model_cache_dir='./dataflow_cache', model_name='dslim/bert-base-NER')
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

`presidio_analyzer`, `presidio_anonymizer`, `tqdm`, `transformers`。
