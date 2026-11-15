# TextNormalizationRefiner

[返回领域目录](index.md) · 清洗与改写 / 通用文本质量与清洗

该算子用于规范化文本中的日期格式和货币格式，统一为标准表示形式。
日期格式统一转换为'YYYY-MM-DD'形式，货币格式转换为'金额 USD'形式，提高数据一致性。
输入参数：
- 无初始化参数
运行参数：
- input_key：输入文本字段名
输出参数：
- 处理后的DataFrame，包含格式规范化的文本
- 返回包含输入字段名的列表，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.general_text.refine.text_normalization_refiner import TextNormalizationRefiner
```

源码：`dataflow/operators/general_text/refine/text_normalization_refiner.py:10`；SHA-256：`94015d49eb739a4a309ddbaa889a9e38b21ba835db64324dda3c5b3a01393f5b`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
TextNormalizationRefiner()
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

`tqdm`。
