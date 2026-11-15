# MetaSampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 预训练文本

通过LLM评估文本的多个元属性，包括文本结构、多样性与复杂性、流畅性与可理解性、安全性、教育价值以及内容准确性与有效性。
输入参数：
- llm_serving：LLM服务对象，需实现LLMServingABC接口
- dimensions：评估维度列表，每个维度对应的字典中包含dimension_name，description，和示例字段：
   * dimension_name：维度名称
   * description：维度的描述
   * example_list：包含示例文本和得分的列表
- input_key：输入文本字段名
输出参数：
- 包含6个评估维度得分的DataFrame，列名为：Text Structure, Diversity & Complexity, Fluency & Understandability, Safety, Educational Value, Content Accuracy & Effectiveness

## 导入与源码

```python
from dataflow.operators.text_pt.eval.meta_sample_evaluator import MetaSampleEvaluator
```

源码：`dataflow/operators/text_pt/eval/meta_sample_evaluator.py:103`；SHA-256：`de2da56748350d69a1bf49e5ae750ef05d9f653a04d1ebf0c6f37bb2e0c3383f`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
MetaSampleEvaluator(llm_serving: LLMServingABC=None, dimensions: list[dict]=example_dimensions)
run(storage: DataFlowStorage, input_key: str)
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## Prompt / 装饰器约束

```python
prompt_restrict(MetaPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
