# CCNetDeduplicateFilter

[返回领域目录](index.md) · 过滤与选样 / 预训练文本

CCNet去重方法，基于SHA-1哈希算法的前N位进行重复识别，实现精确去重。

初始化参数：
- bit_length: 哈希值的位数，默认为64位

运行参数：
- input_keys: 用于计算哈希的多个字段列表（与input_key二选一）
- input_key: 用于计算哈希的单个字段名（与input_keys二选一）
- output_key: 去重标记字段名，默认为'minhash_deduplicated_label'

输出说明：标记为1的数据表示首次出现，标记为0的数据表示重复数据

## 导入与源码

```python
from dataflow.operators.text_pt.filter.ccnet_deduplicate_filter import CCNetDeduplicateFilter
```

源码：`dataflow/operators/text_pt/filter/ccnet_deduplicate_filter.py:43`；SHA-256：`686b8db874e81d9f7c7aa36ff22c8003640b880cbeb1d02eb308c9e2410d1349`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
CCNetDeduplicateFilter(bit_length: int=64)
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

`tqdm`。
