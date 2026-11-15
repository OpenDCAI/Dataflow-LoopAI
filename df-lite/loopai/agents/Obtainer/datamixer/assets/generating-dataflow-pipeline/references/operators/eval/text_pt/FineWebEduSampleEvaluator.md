# FineWebEduSampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 预训练文本

基于Fineweb-Edu分类器评估文本的教育价值。该分类器使用预训练的序列分类模型对文本进行评估，返回0-1之间的分数，分数越高表示文本的教育价值越高。适用于筛选具有教育意义的文本内容。
输入参数：
- text: 待评估的文本字符串
输出参数：
- float: 0-1之间的教育价值分数，越高表示教育价值越大

## 导入与源码

```python
from dataflow.operators.text_pt.eval.fineweb_edu_sample_evaluator import FineWebEduSampleEvaluator
```

源码：`dataflow/operators/text_pt/eval/fineweb_edu_sample_evaluator.py:11`；SHA-256：`c2d86bd3e581861e7ca4315f0f61c3387b5c5fd9cacbe896ebaef3c7cbab0c20`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
FineWebEduSampleEvaluator(model_cache_dir: str='./dataflow_cache', device: str='cuda')
run(storage: DataFlowStorage, input_key: str, output_key: str='FinewebEduScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'FinewebEduScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`, `torch`, `tqdm`, `transformers`。
