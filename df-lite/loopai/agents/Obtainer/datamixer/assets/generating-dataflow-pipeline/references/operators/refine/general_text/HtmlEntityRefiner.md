# HtmlEntityRefiner

[返回领域目录](index.md) · 清洗与改写 / 通用文本质量与清洗

去除文本中的HTML实体，包括标准实体（如&nbsp;、&lt;）和各种变体形式（全角符号、中文分号等）。支持自定义需要移除的HTML实体列表。输入参数：
- html_entities：需要移除的HTML实体列表，默认为包含常见实体的列表
- input_key：输入文本字段名
输出参数：
- 包含移除HTML实体后文本的DataFrame
- 返回输入字段名，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.general_text.refine.html_entity_refiner import HtmlEntityRefiner
```

源码：`dataflow/operators/general_text/refine/html_entity_refiner.py:9`；SHA-256：`9a3323ca07d8394023de39bd67c9f27f8b3f7b2b93a660be312c367538baf576`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
HtmlEntityRefiner(html_entities: list=['nbsp', 'lt', 'gt', 'amp', 'quot', 'apos', 'hellip', 'ndash', 'mdash', 'lsquo', 'rsquo', 'ldquo', 'rdquo'])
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
