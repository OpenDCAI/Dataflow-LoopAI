# QuratingSampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 预训练文本

通过Qurating模型(princeton-nlp/QuRater-1.3B)从四个维度评估文本质量：写作风格(writing_style)、所需专业程度(required_expertise)、事实与趣闻(facts_and_trivia)和教育价值(educational_value)。每个维度返回0-1之间的分数，综合评估文本的整体质量。
输入参数：
- text: 待评估的文本字符串
- labels: 评估维度列表，默认为['writing_style', 'required_expertise', 'facts_and_trivia', 'educational_value']
输出参数：
- dict: 包含各维度分数的字典，键为维度名称，值为0-1之间的分数

## 导入与源码

```python
from dataflow.operators.text_pt.eval.qurating_sample_evaluator import QuratingSampleEvaluator
```

源码：`dataflow/operators/text_pt/eval/qurating_sample_evaluator.py:12`；SHA-256：`72698c491f1415875b2b34451a344806ca0d8229ee05c8e48cace8655a33b732`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
QuratingSampleEvaluator(map_batch_size: int=512, num_workers: int=1, device_batch_size: int=16, device: str='cuda', labels: list=['writing_style', 'required_expertise', 'facts_and_trivia', 'educational_value'], model_cache_dir: str='./dataflow_cache')
run(storage: DataFlowStorage, input_key: str, output_key: str)
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | 必填 |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`datasets`, `torch`, `tqdm`。
