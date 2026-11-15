# CodeQualityScoreFilter

[返回领域目录](index.md) · 过滤与选样 / 代码

基于LLM生成的代码质量分数过滤代码样本，评估正确性、完整性、清晰度、最佳实践和效率。

评估维度：
- 正确性：代码语法和逻辑是否正确
- 完整性：代码是否完整实现功能
- 清晰度：代码是否清晰易懂
- 最佳实践：是否遵循编程最佳实践
- 效率：代码执行效率如何

输入参数：
- input_code_key: 输入代码字段名
- input_instruction_key: 输入指令字段名
- output_score_key: 输出打分字段名 (默认: 'quality_score')
- output_feedback_key: 输出反馈字段名 (默认: 'quality_feedback')
- output_key: 输出过滤标签字段名 (默认: 'quality_score_filter_label')
- min_score: 最小质量分数阈值 (默认: 7)
- max_score: 最大质量分数阈值 (默认: 10)

输出参数：
- 过滤后的DataFrame，仅保留质量分数在指定范围内的代码样本
- 返回包含质量分数标签字段名的列表

## 导入与源码

```python
from dataflow.operators.code.filter.code_quality_score_filter import CodeQualityScoreFilter
```

源码：`dataflow/operators/code/filter/code_quality_score_filter.py:11`；SHA-256：`ddded8e57091a6bbe262f68ed411cb7e7c53443438b3f2d1dbe8064cab8a7018`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
CodeQualityScoreFilter(llm_serving: LLMServingABC, min_score: int=7, max_score: int=10)
run(storage: DataFlowStorage, input_instruction_key: str, input_code_key: str, output_score_key='quality_score', output_feedback_key='quality_feedback', output_key: str='quality_score_filter_label')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_instruction_key` | 必填 |
| `input_code_key` | 必填 |
| `output_score_key` | `'quality_score'` |
| `output_feedback_key` | `'quality_feedback'` |
| `output_key` | `'quality_score_filter_label'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`, `pandas`。
