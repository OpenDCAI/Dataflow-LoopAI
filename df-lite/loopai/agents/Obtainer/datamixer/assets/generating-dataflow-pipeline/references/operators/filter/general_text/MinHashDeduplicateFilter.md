# MinHashDeduplicateFilter

[返回领域目录](index.md) · 过滤与选样 / 通用文本质量与清洗

结合MinHash与LSH（局部敏感哈希）实现高效近似去重。将文本转换为MinHash签名，使用LSH快速查找相似文本，实现大规模数据集的近似去重。
输入参数：
- num_perm：生成MinHash签名的排列数
- threshold：相似度阈值，超过此阈值判定为相似文本
- use_n_gram：是否使用n-gram分词
- ngram：n-gram的n值
输出参数：
- 去重后的DataFrame，仅保留唯一文本
- 返回包含去重标签字段名的列表

## 导入与源码

```python
from dataflow.operators.general_text.filter.minhash_deduplicate_filter import MinHashDeduplicateFilter
```

源码：`dataflow/operators/general_text/filter/minhash_deduplicate_filter.py:9`；SHA-256：`444286a1408b646a3423af51339c0209475447c46a3537096d6dfcd866315e8d`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
MinHashDeduplicateFilter(num_perm=128, threshold=0.9, use_n_gram=True, ngram=5)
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

`datasketch`, `tqdm`。
