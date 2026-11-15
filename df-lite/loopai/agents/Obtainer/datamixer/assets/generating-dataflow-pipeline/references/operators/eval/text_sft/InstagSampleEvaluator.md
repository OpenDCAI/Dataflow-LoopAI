# InstagSampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 指令微调数据

使用Instag评分器评估指令的内容多样性和意图标签。通过分析指令文本生成相关标签，标签数量越多表示内容多样性越大，同时返回标签的详细解释。基于OFA-Sys/InsTagger模型实现。
输入参数：
- query: 待评估的指令文本
输出参数：
- int: 标签数量（内容多样性指标）
- list: 包含标签和解释的字典列表

## 导入与源码

```python
from dataflow.operators.text_sft.eval.instag_sample_evaluator import InstagSampleEvaluator
```

源码：`dataflow/operators/text_sft/eval/instag_sample_evaluator.py:13`；SHA-256：`6026568526935e093cb54b074aa83633831db4e73c4845511287ccbe88d65175`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
InstagSampleEvaluator(model_cache_dir='./dataflow_cache', device='cuda', max_new_tokens=1024, temperature=0, do_sample=False, num_return_sequences=1, return_dict_in_generate=True)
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

- 未显式返回值。

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`, `pandas`, `torch`, `tqdm`, `transformers`。
