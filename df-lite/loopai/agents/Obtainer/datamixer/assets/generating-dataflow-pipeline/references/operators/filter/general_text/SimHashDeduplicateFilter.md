# SimHashDeduplicateFilter

[返回领域目录](index.md) · 过滤与选样 / 通用文本质量与清洗

使用SimHash算法通过汉明距离识别相似文本，执行近似去重操作。将文本转换为固定长度的指纹，通过计算指纹间的汉明距离判断文本相似度。
相比语义去重速度更快，适合大规模数据集的快速去重预处理，尤其适用于检测字符层面相似的文本。
输入参数：
- fingerprint_size：指纹长度，默认为64位
- bound：相似度阈值，值越小表示允许的相似度越低，默认为0.1（即相似度大于0.9视为重复）
- input_keys：多个输入字段名列表，与input_key二选一
- input_key：单个输入字段名，与input_keys二选一
- output_key：去重结果字段名，默认为'minhash_deduplicated_label'
输出参数：
- 过滤后的DataFrame，仅保留相似性低于阈值的唯一样本（标记为1的样本）
- 返回包含去重结果字段名的列表，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.general_text.filter.simhash_deduplicate_filter import SimHashDeduplicateFilter
```

源码：`dataflow/operators/general_text/filter/simhash_deduplicate_filter.py:15`；SHA-256：`4f082c1633b186459f65501043f9924cf6eeb8a0a7c202f2f595fac1373221c5`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
SimHashDeduplicateFilter(fingerprint_size: int=64, bound: float=0.1)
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

`simhash`, `tqdm`。
