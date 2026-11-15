# RemoveEmoticonsRefiner

[返回领域目录](index.md) · 清洗与改写 / 通用文本质量与清洗

该算子用于移除文本中的文本型表情符号，例如':-)'、':D'、':('等字符组合表情。
基于预定义的表情符号字典进行匹配替换，支持多种常见文本表情模式。
输入参数：
- 无初始化参数
运行参数：
- input_key：输入文本字段名
输出参数：
- 处理后的DataFrame，包含去除文本表情的文本
- 返回包含输入字段名的列表，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.general_text.refine.remove_emoticons_refiner import RemoveEmoticonsRefiner
```

源码：`dataflow/operators/general_text/refine/remove_emoticons_refiner.py:9`；SHA-256：`a23a1e4bfab3c414753d6fc51bda6d89b36a73d15ed04899915d34501bb96063`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
RemoveEmoticonsRefiner()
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
