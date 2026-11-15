# ReferenceRemoverRefiner

[返回领域目录](index.md) · 清洗与改写 / 通用文本质量与清洗

删除文本中未闭合的引用标签和引用链接，包括<ref>标签和{{cite}}模板的各种完整和不完整形式。净化文本中的引用标记。输入参数：
- input_key：输入文本字段名
输出参数：
- 包含移除引用标记后文本的DataFrame
- 返回输入字段名，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.general_text.refine.ref_removal_refiner import ReferenceRemoverRefiner
```

源码：`dataflow/operators/general_text/refine/ref_removal_refiner.py:9`；SHA-256：`3c79459bec9cad4f2fcada231922cfb968b2eaa158367f275726b621caaba3c5`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
ReferenceRemoverRefiner()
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
