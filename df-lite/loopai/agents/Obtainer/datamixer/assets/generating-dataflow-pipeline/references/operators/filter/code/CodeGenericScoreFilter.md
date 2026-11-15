# CodeGenericScoreFilter

[返回领域目录](index.md) · 过滤与选样 / 代码

基于数值分数列直接过滤数据集，提供灵活的阈值比较方法。

比较方法：
- greater_equal: 分数 >= 阈值
- greater: 分数 > 阈值
- less_equal: 分数 <= 阈值
- less: 分数 < 阈值
- equal: 分数 = 阈值

输入参数：
- input_key: 包含分数的字段名
- output_key: 输出标签字段名 (默认: 'generic_score_filter_label')
- score_threshold: 分数阈值 (默认: 8)
- filter_method: 比较方法 (默认: 'greater_equal')

输出参数：
- 过滤后的DataFrame，仅保留符合分数条件的样本
- 返回包含输出标签字段名的列表

## 导入与源码

```python
from dataflow.operators.code.filter.code_score_filter import CodeGenericScoreFilter
```

源码：`dataflow/operators/code/filter/code_score_filter.py:12`；SHA-256：`3bf526753effdbc724daad6a0879c89e6a61b1540458c373e7c34545f0ef8019`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
CodeGenericScoreFilter(score_threshold: int=8, filter_method: Literal['greater', 'greater_equal', 'less', 'less_equal', 'equal']='greater_equal')
run(storage: DataFlowStorage, input_key: str, output_key: str='generic_score_filter_label') -> List[str]
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'generic_score_filter_label'` |

## 执行与返回

Execute the filtering process.

Reads data from storage, applies the filter based on the score,
and writes the filtered data back to storage.

Args:
    storage: Data storage object
    input_key: Field name containing the score
    output_key: Key name for output label
    score_threshold: Numerical threshold for filtering
    filter_method: Comparison method to use

Returns:
    List[str]: List containing output key name

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
