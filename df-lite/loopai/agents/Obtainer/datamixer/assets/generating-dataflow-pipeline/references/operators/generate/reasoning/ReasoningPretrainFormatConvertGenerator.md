# ReasoningPretrainFormatConvertGenerator

[返回领域目录](index.md) · 生成与构造 / 数学与通用推理

该算子用于将SFT格式数据转换为预训练格式。

输入参数：
- read_key_question：问题字段名
- read_key_answer：答案字段名
- output_key：输出文本字段名

输出参数：
- output_key：输出文本字段名，包含问题和答案的拼接结果
- 输出文件：转换后的预训练格式数据文件路径

## 导入与源码

```python
from dataflow.operators.reasoning.generate.reasoning_pretrain_format_convert_generator import ReasoningPretrainFormatConvertGenerator
```

源码：`dataflow/operators/reasoning/generate/reasoning_pretrain_format_convert_generator.py:9`；SHA-256：`e8b841991beb87ccf8974230d88a25c9c54f107ba5d8bb4d200f341330accdb5`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
ReasoningPretrainFormatConvertGenerator()
run(storage: DataFlowStorage, input_read_key_question: str='question', input_read_key_answer: str='answer', output_key: str='text')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_read_key_question` | `'question'` |
| `input_read_key_answer` | `'answer'` |
| `output_key` | `'text'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[input_read_key_question, input_read_key_answer, output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
