# HashDeduplicateFilter

[返回领域目录](index.md) · 过滤与选样 / 通用文本质量与清洗

使用多种哈希函数对文本进行精确去重，支持md5、sha256或xxh3算法。通过计算文本的哈希值识别重复数据。

初始化参数：
- hash_func: 哈希函数名称，可选'md5'、'sha256'或'xxh3'，默认为'md5'

运行参数：
- input_keys: 用于计算哈希的多个字段列表（与input_key二选一）
- input_key: 用于计算哈希的单个字段名（与input_keys二选一）
- output_key: 去重标记字段名，默认为'minhash_deduplicated_label'

输出说明：标记为1的数据表示首次出现，标记为0的数据表示重复数据
算法特点：
- md5: 128位哈希值，平衡速度和唯一性
- sha256: 256位哈希值，更高安全性，速度较慢
- xxh3: 128位哈希值，最快的哈希算法

## 导入与源码

```python
from dataflow.operators.general_text.filter.hash_deduplicate_filter import HashDeduplicateFilter
```

源码：`dataflow/operators/general_text/filter/hash_deduplicate_filter.py:10`；SHA-256：`bd1053b1fed83658701d437b19047d49b50f172acdc3d47ee96d81e629dd185a`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
HashDeduplicateFilter(hash_func: str='md5')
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
