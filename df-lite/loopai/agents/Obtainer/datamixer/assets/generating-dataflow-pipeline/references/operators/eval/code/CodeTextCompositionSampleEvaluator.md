# CodeTextCompositionSampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 代码

基于字符组成评估代码样本，分析字母字符和字母数字字符的比例。

评估指标：
- CodeTextCompositionAlphaRatio: 字母字符比例
- CodeTextCompositionAlnumRatio: 字母数字字符比例
- CodeTextCompositionScore: 综合字符组成得分 (0-1，1表示通过字符组成检查)

输入要求：需要包含'text'和'language'列

输出参数：
- CodeTextCompositionAlphaRatio: 字母字符比例
- CodeTextCompositionAlnumRatio: 字母数字字符比例
- CodeTextCompositionScore: 综合字符组成得分

## 导入与源码

```python
from dataflow.operators.code.eval.code_text_composition_sample_evaluator import CodeTextCompositionSampleEvaluator
```

源码：`dataflow/operators/code/eval/code_text_composition_sample_evaluator.py:11`；SHA-256：`b3fbd7180f0d6c1d1474824f9420c6d3c3af9b931f21ec9dd6ba1ee90f402736`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
CodeTextCompositionSampleEvaluator()
run(storage: DataFlowStorage, input_key: str)
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |

## 执行与返回

Execute character composition evaluation operation.

Args:
    storage: Data storage object
    input_key: Key name for input data

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`, `tqdm`。
