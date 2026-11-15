# SmilesEquivalenceDatasetEvaluator

[返回领域目录](index.md) · 评估与分类 / 化学文本与 SMILES

评估 golden_label 与 synth_smiles 的 SMILES 等价性并计算分数。逐块输出 final_result、块内得分与准确率，并统计全局总分。

## 导入与源码

```python
from dataflow.operators.chemistry.eval.smiles_equivalence_dataset_evaluator import SmilesEquivalenceDatasetEvaluator
```

源码：`dataflow/operators/chemistry/eval/smiles_equivalence_dataset_evaluator.py:11`；SHA-256：`6b64a62077fb48bdaadf3cd5f27fb54734a1c5796d7598add67346b35972dcd0`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
SmilesEquivalenceDatasetEvaluator(llm_serving: LLMServingABC=None)
run(storage: DataFlowStorage, input_golden_key: str='golden_label', input_synth_key: str='synth_smiles', output_key: str='final_result')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_golden_key` | `'golden_label'` |
| `input_synth_key` | `'synth_smiles'` |
| `output_key` | `'final_result'` |

## 执行与返回

dataframe 视作读取到的 JSON（每行一个块），按照给定 key 取出 golden/synth，写回评估结果。
返回 output_key（供后续算子引用）。

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `output_key`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`, `rdkit`。

## 使用注意

字符串相同与分子等价不同，使用分子等价性结果判定。
