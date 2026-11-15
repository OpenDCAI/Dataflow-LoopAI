# CodeEncodedDataSampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 代码

基于编码数据模式评估代码样本，检测Base64、十六进制和Unicode转义序列。

评估指标：
- CodeEncodedDataBase64Ratio: Base64编码数据比例
- CodeEncodedDataHexRatio: 十六进制数据比例
- CodeEncodedDataUnicodeRatio: Unicode转义序列比例
- CodeEncodedDataScore: 综合编码数据得分 (0-1，1表示通过编码数据检查)

输入要求：需要包含'text'列

输出参数：
- CodeEncodedDataBase64Ratio: Base64编码数据比例
- CodeEncodedDataHexRatio: 十六进制数据比例
- CodeEncodedDataUnicodeRatio: Unicode转义序列比例
- CodeEncodedDataScore: 综合编码数据得分

## 导入与源码

```python
from dataflow.operators.code.eval.code_encoded_data_sample_evaluator import CodeEncodedDataSampleEvaluator
```

源码：`dataflow/operators/code/eval/code_encoded_data_sample_evaluator.py:12`；SHA-256：`768770084b70bc1684475e9c3e620ba87cc6c736cd4bf93271ec344cff507f67`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
CodeEncodedDataSampleEvaluator()
run(storage: DataFlowStorage, input_key: str)
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |

## 执行与返回

Execute encoded data pattern evaluation operation.

Args:
    storage: Data storage object
    input_key: Key name for input data

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`, `tqdm`。
