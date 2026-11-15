# TreeinstructFilter

[返回领域目录](index.md) · 过滤与选样 / 指令微调数据

基于TreeinstructScore打分器的得分对数据进行过滤。通过生成语法树的节点数来衡量指令复杂性，节点越多表示指令越复杂。
适用于筛选特定复杂度范围内的指令数据，平衡数据集难度分布，优化模型训练效果。
输入参数：
- min_score：保留样本的最小语法树节点数阈值，默认为7
- max_score：保留样本的最大语法树节点数阈值，默认为100
- llm_serving：LLM服务对象，需实现LLMServingABC接口
- input_key：输入指令字段名
- output_key：语法树节点数字段名，默认为'TreeinstructScore'
输出参数：
- 过滤后的DataFrame，仅保留语法树节点数在[min_score, max_score]范围内的样本
- 返回包含语法树节点数字段名的列表，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.text_sft.filter.treeinstruct_filter import TreeinstructFilter
```

源码：`dataflow/operators/text_sft/filter/treeinstruct_filter.py:9`；SHA-256：`85b42d3f268ca21b4000d9f9ca2240d5ae342ae155a06b6a6fcb958373311b68`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
TreeinstructFilter(min_score: int=7, max_score: int=100, llm_serving: LLMServingABC=None)
run(storage: DataFlowStorage, input_key: str, output_key: str='TreeinstructScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'TreeinstructScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`。
