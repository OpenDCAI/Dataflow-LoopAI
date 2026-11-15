# ReasoningAnswerTokenLengthFilter

[返回领域目录](index.md) · 过滤与选样 / 数学与通用推理

该算子根据token数量过滤过长的答案。

输入参数：
- max_answer_token_length：最大token数
- tokenizer_dir：分词器路径
- read_min/max_score：分数范围

输出参数：
- 长度合规返回1，否则返回0

## 导入与源码

```python
from dataflow.operators.reasoning.filter.reasoning_answer_token_length_filter import ReasoningAnswerTokenLengthFilter
```

源码：`dataflow/operators/reasoning/filter/reasoning_answer_token_length_filter.py:11`；SHA-256：`164fcb95f710c3142bdc80dfcd8f895588cf950db83e7f1e35fec3f80b74967f`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
ReasoningAnswerTokenLengthFilter(max_answer_token_length: int=8192, tokenizer_dir: str='Qwen/Qwen2.5-0.5B-Instruct')
run(storage: DataFlowStorage, input_key: str='generated_cot') -> list
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'generated_cot'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.input_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`, `tqdm`, `transformers`。
