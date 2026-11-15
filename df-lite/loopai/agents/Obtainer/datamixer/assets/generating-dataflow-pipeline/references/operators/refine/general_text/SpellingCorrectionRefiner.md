# SpellingCorrectionRefiner

[返回领域目录](index.md) · 清洗与改写 / 通用文本质量与清洗

该算子用于通过SymSpell算法对文本中的拼写错误进行纠正，支持自定义编辑距离和词典路径。
若本地词典不存在则自动下载，使用近似字符串匹配实现拼写纠错功能。
输入参数：
- max_edit_distance：最大编辑距离，默认为2
- prefix_length：前缀长度，默认为7
- dictionary_path：词典路径，默认为'frequency_dictionary_en_82_765.txt'
运行参数：
- input_key：输入文本字段名
输出参数：
- 处理后的DataFrame，包含纠正拼写错误的文本
- 返回包含输入字段名的列表，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.general_text.refine.spelling_correction_refiner import SpellingCorrectionRefiner
```

源码：`dataflow/operators/general_text/refine/spelling_correction_refiner.py:12`；SHA-256：`9a1088ae144f70ddbec89904fb1a4cffa810d19fd9618615e149ab06a4aea86f`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
SpellingCorrectionRefiner(max_edit_distance: int=2, prefix_length: int=7, dictionary_path: str='frequency_dictionary_en_82_765.txt')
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

`requests`, `symspellpy`, `tqdm`。
