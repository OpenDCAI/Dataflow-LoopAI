# SemDeduplicateFilter

[返回领域目录](index.md) · 过滤与选样 / 通用文本质量与清洗

基于BERT语义相似度识别语义重复文本，执行近似去重操作。通过计算文本嵌入向量间的余弦相似度，识别语义相似的文本并保留唯一样本。
支持多字段组合作为去重依据，可有效去除内容相似但表述不同的重复数据，提高数据集多样性。
输入参数：
- eps：相似度阈值，值越小表示允许的相似度越低，默认为0.05（即余弦相似度大于0.95视为重复）
- model_name：预训练模型名称，默认为'sentence-transformers/all-MiniLM-L6-v2'
- model_cache_dir：模型缓存目录，默认为'./dataflow_cache'
- device：模型运行设备，默认为'cuda'
- input_keys：多个输入字段名列表，与input_key二选一
- input_key：单个输入字段名，与input_keys二选一
- output_key：去重结果字段名，默认为'minhash_deduplicated_label'
输出参数：
- 过滤后的DataFrame，仅保留语义不重复的样本（标记为1的样本）
- 返回包含去重结果字段名的列表，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.general_text.filter.sem_deduplicate_filter import SemDeduplicateFilter
```

源码：`dataflow/operators/general_text/filter/sem_deduplicate_filter.py:63`；SHA-256：`8691e20b83242089117529d0008ca13b7bc9678e9d8c4fc37465245954d64f79`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
SemDeduplicateFilter(eps: float=0.05, model_name: str='sentence-transformers/all-MiniLM-L6-v2', model_cache_dir: str='./dataflow_cache', device: str='cuda')
run(storage: DataFlowStorage, input_keys: list=None, input_key: str=None, output_key: str='minhash_deduplicated_label')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_keys` | `None` |
| `input_key` | `None` |
| `output_key` | `'minhash_deduplicated_label'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`torch`, `tqdm`, `transformers`, `xxhash`。
