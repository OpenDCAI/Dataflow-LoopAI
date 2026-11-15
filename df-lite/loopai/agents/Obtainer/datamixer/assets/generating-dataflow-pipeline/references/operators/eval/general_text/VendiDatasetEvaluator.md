# VendiDatasetEvaluator

[返回领域目录](index.md) · 评估与分类 / 通用文本质量与清洗

通过计算VendiScore来评估数据集的多样性，使用BERT和SimCSE模型生成嵌入并计算分数。
输入参数：
- device：计算设备，默认为'cuda'
- input_key：输入文本字段名
输出参数：
- BERTVendiScore：基于BERT的多样性得分
- SimCSEVendiScore：基于SimCSE的多样性得分

## 导入与源码

```python
from dataflow.operators.general_text.eval.vendi_dataset_evaluator import VendiDatasetEvaluator
```

源码：`dataflow/operators/general_text/eval/vendi_dataset_evaluator.py:11`；SHA-256：`b04bdbe4caa00cfdeb6c877baa1c84c7df75ac27d2b92d83bb5592f011a594ab`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
VendiDatasetEvaluator(device='cuda')
run(storage: DataFlowStorage, input_key: str)
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `vendiscore`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`, `vendi_score`。
