# ReasoningAnswerExtractionQwenMathEvalGenerator

[返回领域目录](index.md) · 生成与构造 / 数学与通用推理

该算子用于从数学问题回答中提取规范化答案表达式，进行字符串清洗、单位处理和格式标准化。

输入参数：
- input_key：输入数据字段名
- answer_key：原始答案字段名
- output_key：处理后的答案字段名
- unit_texts：需要过滤的单位文本列表

输出参数：
- output_key：标准化后的数学表达式字段

## 导入与源码

```python
from dataflow.operators.reasoning.generate.reasoning_answer_extraction_qwenmatheval_generator import ReasoningAnswerExtractionQwenMathEvalGenerator
```

源码：`dataflow/operators/reasoning/generate/reasoning_answer_extraction_qwenmatheval_generator.py:15`；SHA-256：`e556eeae1c07f1694656d388331c668ca734fe8d7e344f7f0e685ff69e617b6b`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
ReasoningAnswerExtractionQwenMathEvalGenerator(dataset_name: str=None)
run(storage: DataFlowStorage, input_key: str='pseudo_correct_solution_example', output_key: str='extraction')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'pseudo_correct_solution_example'` |
| `output_key` | `'extraction'` |

## 执行与返回

Executes the answer extraction process.

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`, `tqdm`, `word2number`。
