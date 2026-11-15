# RemoveImageRefsRefiner

[返回领域目录](index.md) · 清洗与改写 / 通用文本质量与清洗

该算子用于去除文本中的图片引用格式，包括Markdown图片链接、图片编号、特殊符号组合等图像引用模式。
通过多模式正则表达式匹配，识别并移除多种图片引用格式。
输入参数：
- 无初始化参数
运行参数：
- input_key：输入文本字段名
输出参数：
- 处理后的DataFrame，包含去除图片引用的文本
- 返回包含输入字段名的列表，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.general_text.refine.remove_image_ref_refiner import RemoveImageRefsRefiner
```

源码：`dataflow/operators/general_text/refine/remove_image_ref_refiner.py:9`；SHA-256：`ccbe72f92a7ae532d0987fa358a5a057e9e88d2433dc3ab5f70250eb5f9d7aaa`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
RemoveImageRefsRefiner()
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
