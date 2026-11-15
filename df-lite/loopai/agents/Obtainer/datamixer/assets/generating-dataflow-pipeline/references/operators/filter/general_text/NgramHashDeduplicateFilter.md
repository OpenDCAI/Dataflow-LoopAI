# NgramHashDeduplicateFilter

[返回领域目录](index.md) · 过滤与选样 / 通用文本质量与清洗

结合n-gram技术与哈希算法识别相似文本，实现近似去重。将文本分割为多个n-gram片段，计算每个片段的哈希值，通过比较哈希集合的相似度来判断文本相似性。
输入参数：
- n_gram：将文本分割的片段数量
- hash_func：哈希函数类型，支持'md5'、'sha256'和'xxh3'
- diff_size：哈希集合差异阈值，小于此值判定为相似文本
输出参数：
- 去重后的DataFrame，仅保留唯一文本
- 返回包含去重标签字段名的列表

## 导入与源码

```python
from dataflow.operators.general_text.filter.ngramhash_deduplicate_filter import NgramHashDeduplicateFilter
```

源码：`dataflow/operators/general_text/filter/ngramhash_deduplicate_filter.py:10`；SHA-256：`35e336ccbc5a13f5ea88ecaeec92f7dfc949bba77362f6095272d34b6ed6f87a`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
NgramHashDeduplicateFilter(n_gram: int=3, hash_func: str='md5', diff_size: int=1)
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

`tqdm`, `xxhash`。
