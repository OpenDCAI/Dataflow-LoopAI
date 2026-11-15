# CodeTextCompositionFilter

[返回领域目录](index.md) · 过滤与选样 / 代码

基于CodeTextCompositionSampleEvaluator的得分过滤代码样本，移除二进制文件、加密内容和不可读文本。

评估指标：
- 字母字符比例：普通语言需要>=25%
- 字母数字字符比例：汇编语言需要>=25%
- 综合字符组成得分：0-1，1表示通过检查

输入参数：
- input_key: 输入字段名（需要包含'text'和'language'列）
- output_key: 输出标签字段名 (默认: 'text_composition_filter_label')
- min_score: 最小字符组成得分阈值 (默认: 1.0)
- max_score: 最大字符组成得分阈值 (默认: 1.0)

输出参数：
- 过滤后的DataFrame，仅保留字符组成得分在指定范围内的代码样本
- 返回包含字符组成得分标签字段名的列表

## 导入与源码

```python
from dataflow.operators.code.filter.code_text_composition_filter import CodeTextCompositionFilter
```

源码：`dataflow/operators/code/filter/code_text_composition_filter.py:12`；SHA-256：`779ef86f0a0ed0b0357e9182b4de60378279115d877e24b6ea8dbf550736704e`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
CodeTextCompositionFilter(min_score: float=1.0, max_score: float=1.0)
run(storage: DataFlowStorage, input_key: str, output_key: str='text_composition_filter_label')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'text_composition_filter_label'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`, `pandas`。
