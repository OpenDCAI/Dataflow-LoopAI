# AlpagasusFilter

[返回领域目录](index.md) · 过滤与选样 / 指令微调数据

基于AlpagasusScorer打分器的得分对数据进行过滤。通过调用GPT模型评估指令的质量，返回一个质量得分。

初始化参数：
- min_score: 最低分数阈值，默认为3
- max_score: 最高分数阈值，默认为5
- llm_serving: LLM服务实例
- dimension: 评估维度，默认为'quality'（质量）

运行参数：
- input_instruction_key: 输入指令字段名
- input_input_key: 输入内容字段名
- input_output_key: 输出内容字段名
- output_key: 输出分数字段名，默认为'AlpagasusScore'

过滤逻辑：保留分数在[min_score, max_score]范围内的数据

## 导入与源码

```python
from dataflow.operators.text_sft.filter.alpagasus_filter import AlpagasusFilter
```

源码：`dataflow/operators/text_sft/filter/alpagasus_filter.py:9`；SHA-256：`9d8b3153721b6bf499216d7edd597142725ca3933e5b2ba8e0ffe61fff4ed4ab`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
AlpagasusFilter(min_score=3, max_score=5, llm_serving: LLMServingABC=None, dimension='quality')
run(storage: DataFlowStorage, input_instruction_key: str, input_input_key: str, input_output_key: str, output_key: str='AlpagasusScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_instruction_key` | 必填 |
| `input_input_key` | 必填 |
| `input_output_key` | 必填 |
| `output_key` | `'AlpagasusScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`
