# Task2VecDatasetEvaluator

[返回领域目录](index.md) · 评估与分类 / 通用文本质量与清洗

使用Task2Vec方法评估数据集的多样性，通过计算样本嵌入的余弦距离矩阵来量化多样性。
输入参数：
- device：计算设备，默认为'cuda'
- sample_nums：采样次数，默认为10
- sample_size：每次采样样本数，默认为1
- method：嵌入方法，可选'montecarlo'或'variational'，默认为'montecarlo'
- model_cache_dir：模型缓存目录，默认为'./dataflow_cache'
- input_key：输入文本字段名
输出参数：
- Task2VecDiversityScore：多样性得分
- ConfidenceInterval：置信区间

## 导入与源码

```python
from dataflow.operators.general_text.eval.task2vec_dataset_evaluator import Task2VecDatasetEvaluator
```

源码：`dataflow/operators/general_text/eval/task2vec_dataset_evaluator.py:15`；SHA-256：`de7c8b7da2f74f7b22a1487eb9d60a94d11692501bc50c69ffc9609eb75986c7`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
Task2VecDatasetEvaluator(device='cuda', sample_nums=10, sample_size=1, method: Optional[str]='montecarlo', model_cache_dir='./dataflow_cache')
run(storage: DataFlowStorage, input_key: str)
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `task2vec_score`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`torch`, `transformers`。
