# CodeEncodedDataFilter

[返回领域目录](index.md) · 过滤与选样 / 代码

基于CodeEncodedDataSampleEvaluator的得分过滤代码样本，移除二进制内容和自动生成代码。

评估指标：
- Base64编码数据比例：检测连续64+字符的Base64字符串
- 十六进制数据比例：检测8+个连续的十六进制对
- Unicode转义序列比例：检测8+个连续的\uXXXX序列
- 综合编码数据得分：0-1，1表示通过检查

输入参数：
- input_key: 输入字段名（需要包含'text'列）
- output_key: 输出标签字段名 (默认: 'encoded_data_filter_label')
- min_score: 最小编码数据得分阈值 (默认: 1.0)
- max_score: 最大编码数据得分阈值 (默认: 1.0)

输出参数：
- 过滤后的DataFrame，仅保留编码数据得分在指定范围内的代码样本
- 返回包含编码数据得分标签字段名的列表

## 导入与源码

```python
from dataflow.operators.code.filter.code_encoded_data_filter import CodeEncodedDataFilter
```

源码：`dataflow/operators/code/filter/code_encoded_data_filter.py:13`；SHA-256：`c9a381d465c142372bc035431c19f021c43907f170e8503f2cb4859f80a421db`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
CodeEncodedDataFilter(min_score: float=1.0, max_score: float=1.0)
run(storage: DataFlowStorage, input_key: str, output_key: str='encoded_data_filter_label') -> List[str]
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'encoded_data_filter_label'` |

## 执行与返回

Execute data pattern detection and filtering using evaluator scores.

Args:
    storage: Data storage object
    input_key: Field name containing code text
    output_key: Key name for output label

Returns:
    List[str]: List containing output key name

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`, `pandas`。
