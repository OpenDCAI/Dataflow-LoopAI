# KCenterGreedyFilter

[返回领域目录](index.md) · 过滤与选样 / 通用文本与 QA / 检索

该算子利用 K-Center Greedy 算法从海量文档片段中挑选出具有代表性的样本（Coreset），常用于多样化种子 QA 对的生成。

输入参数:
- input_key: 包含文档内容的字段名（默认 'content'）。
- embedding_serving: 嵌入模型服务实例，用于将文本转换为向量。
- num_samples: 最终需要保留的文档片段数量。

输出:
- 过滤后的数据集，仅包含被选中的代表性文档片段。

## 导入与源码

```python
from dataflow.operators.core_text.filter.kcentergreedy_filter import KCenterGreedyFilter
```

源码：`dataflow/operators/core_text/filter/kcentergreedy_filter.py:140`；SHA-256：`b38022c5d6f79fa2db9c23027e81370dc97e3c886a72a2c2396877d20aabd9e1`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
KCenterGreedyFilter(num_samples: int, embedding_serving: LLMServingABC=None)
run(storage: DataFlowStorage, input_key: str='content') -> list
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'content'` |

## 执行与返回

Execute the answer format filter process

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.input_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`, `pandas`, `torch`。

## 使用注意

先生成 embedding，再按多样性选样；检查 embedding 列与向量维数。
