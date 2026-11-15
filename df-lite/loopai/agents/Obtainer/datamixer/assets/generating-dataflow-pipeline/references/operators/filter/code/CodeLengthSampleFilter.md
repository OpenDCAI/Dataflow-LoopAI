# CodeLengthSampleFilter

[返回领域目录](index.md) · 过滤与选样 / 代码

基于CodeLengthSampleEvaluator的得分过滤代码样本，移除超大文件和格式不良的代码。

评估指标：
- 总行数：检查是否超过100,000行
- 平均行长：普通语言>100字符，特殊语言>100,000字符
- 最大行长：普通语言>1,000字符

输入参数：
- input_key: 输入字段名（需要包含'lines'和'language'列）
- output_key: 输出标签字段名 (默认: 'length_filter_label')
- min_score: 最小长度得分阈值 (默认: 1.0)
- max_score: 最大长度得分阈值 (默认: 1.0)

输出参数：
- 过滤后的DataFrame，仅保留长度得分在指定范围内的代码样本
- 返回包含长度得分标签字段名的列表

## 导入与源码

```python
from dataflow.operators.code.filter.code_length_filter import CodeLengthSampleFilter
```

源码：`dataflow/operators/code/filter/code_length_filter.py:12`；SHA-256：`69296fb8ddb75ea68b735a076e30ee8ceec38aa564d07f38398dc2a74c0adc1e`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
CodeLengthSampleFilter(min_score: float=1.0, max_score: float=1.0)
run(storage: DataFlowStorage, input_key: str, output_key: str='length_filter_label')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'length_filter_label'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`, `pandas`。
