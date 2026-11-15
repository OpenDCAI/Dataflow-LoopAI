# InstagFilter

[返回领域目录](index.md) · 过滤与选样 / 指令微调数据

基于InstagScorer打分器的过滤算子。使用预训练的Instag模型对指令进行分析，返回标签的数量来评估指令的内容多样性。参数包括模型缓存目录(model_cache_dir)、计算设备(device)和最大新生成标记数(max_new_tokens)。过滤范围由min_score和max_score参数控制，标签越多表示内容多样性越大。

## 导入与源码

```python
from dataflow.operators.text_sft.filter.instag_filter import InstagFilter
```

源码：`dataflow/operators/text_sft/filter/instag_filter.py:9`；SHA-256：`f1d10581ca45b065a7e3922f856e64f6f3e08301154a6acdf8bd047d211ea274`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
InstagFilter(min_score=0.0, max_score=1.0, model_cache_dir='./dataflow_cache', device='cuda', max_new_tokens=1024)
run(storage: DataFlowStorage, input_instruction_key: str='instruction', output_key: str='InstagScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_instruction_key` | `'instruction'` |
| `output_key` | `'InstagScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`。
