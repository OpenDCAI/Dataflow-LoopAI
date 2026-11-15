# PresidioFilter

[返回领域目录](index.md) · 过滤与选样 / 通用文本质量与清洗

基于PresidioScorer打分器的得分对数据进行过滤。使用Microsoft Presidio模型识别文本中的私人实体(PII)，返回PII信息个数。
支持识别姓名、邮箱、电话号码、身份证号等多种敏感信息类型，可用于数据隐私保护和合规性检查。
输入参数：
- min_score：保留样本的最小PII数量阈值，默认为0
- max_score：保留样本的最大PII数量阈值，默认为5
- lang：文本语言，默认为'en'
- device：模型运行设备，默认为'cuda'
- model_cache_dir：模型缓存目录，默认为'./dataflow_cache'
输出参数：
- 过滤后的DataFrame，仅保留PII数量在[min_score, max_score]范围内的样本
- 返回包含输出字段名的列表，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.general_text.filter.presidio_filter import PresidioFilter
```

源码：`dataflow/operators/general_text/filter/presidio_filter.py:9`；SHA-256：`0fc72ae04e0c34f338449360ad6d1f528129e60307c5f545833926ffd5b7ecb5`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
PresidioFilter(min_score: int=0, max_score: int=5, lang='en', device='cuda', model_cache_dir='./dataflow_cache')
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

- `[self.output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`。
