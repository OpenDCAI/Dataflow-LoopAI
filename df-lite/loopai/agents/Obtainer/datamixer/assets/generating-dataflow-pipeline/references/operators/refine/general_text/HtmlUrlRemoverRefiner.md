# HtmlUrlRemoverRefiner

[返回领域目录](index.md) · 清洗与改写 / 通用文本质量与清洗

去除文本中的URL链接和HTML标签，净化文本内容。使用正则表达式匹配并移除各种形式的URL和HTML标签。输入参数：
- input_key：输入文本字段名
输出参数：
- 包含净化后文本的DataFrame
- 返回输入字段名，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.general_text.refine.html_url_remover_refiner import HtmlUrlRemoverRefiner
```

源码：`dataflow/operators/general_text/refine/html_url_remover_refiner.py:9`；SHA-256：`c620eb6b8e1854a9c56c5cca9d94844199136566102e48c15c35f6237dfa92c4`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
HtmlUrlRemoverRefiner()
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
