# CiderSampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 通用文本质量与清洗

使用CIDEr指标评估生成文本与参考文本的相似度，基于TF-IDF加权的n-gram重叠度。
输入参数：
- n：最大n-gram长度，默认为4
- sigma：高斯惩罚参数，默认为6.0
- df_mode：文档频率模式，默认为'coco-val-df'
- idf_path：IDF文件路径，默认为预训练COCO数据集IDF
- input_key：生成文本字段名
- reference_key：参考文本字段名
- output_key：输出得分字段名，默认为'CiderScore'
输出参数：
- 包含CIDEr得分的DataFrame

## 导入与源码

```python
from dataflow.operators.general_text.eval.cider_sample_evaluator import CiderSampleEvaluator
```

源码：`dataflow/operators/general_text/eval/cider_sample_evaluator.py:17`；SHA-256：`57dee24540784e9f052b8b052a7b8d2aa2595055c8d8a18b4a9f48d1d4df9ee2`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
CiderSampleEvaluator(n=4, sigma=6.0, df_mode='coco-val-df', idf_path='./dataflow/operators/general_pt/eval/cider/coco-val-df.p')
run(storage: DataFlowStorage, input_key: str, input_reference_key: str, output_key: str='CiderScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `input_reference_key` | 必填 |
| `output_key` | `'CiderScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`tqdm`。
