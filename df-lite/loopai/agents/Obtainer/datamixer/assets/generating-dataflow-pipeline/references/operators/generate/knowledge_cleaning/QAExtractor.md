# QAExtractor

[返回领域目录](index.md) · 生成与构造 / 文档解析与知识清洗

QA对提取器 - 将嵌套的QA_pairs转换为Alpaca微调格式

核心功能:
从结构化的QA对数据中提取问答内容，自动整合推理步骤和支持事实，
输出符合Stanford Alpaca标准的instruction-input-output格式。

初始化参数:
• output_json_file: 输出JSON文件路径 (可选，不指定则只更新DataFrame)
• input_instruction: 统一的指令前缀 (默认: 'Please answer the following question...')

运行参数 (input_key):
• input_qa_key: QA对的字段名 (默认: 'QA_pairs')
• instruction: 本次运行的具体指令内容 (若不填则使用默认指令)
输出字段:
• output_instruction_key: prompt对应的key (若不填则使用默认字段)
• output_question_key: 问题字段 (若不填则使用默认字段)
• output_answer_key: 答案字段 (若不填则使用默认字段)

适用场景: 知识库QA微调、领域问答模型训练instruct input output专门适用于llamafactory

## 导入与源码

```python
from dataflow.operators.knowledge_cleaning.generate.qa_extract import QAExtractor
```

源码：`dataflow/operators/knowledge_cleaning/generate/qa_extract.py:14`；SHA-256：`c8388ba577f26d7a5bdee3ec9182c64774ba4b850b4449b8644ef74b34cfda42`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
QAExtractor(output_json_file: Optional[str]=None, input_instruction: Optional[str]='Please answer the following question based on the provided information.')
run(storage: DataFlowStorage, input_qa_key: str='QA_pairs', output_instruction_key: Optional[str]='instruction', output_question_key: Optional[str]='input', output_answer_key: Optional[str]='output') -> List[str]
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_qa_key` | `'QA_pairs'` |
| `output_instruction_key` | `'instruction'` |
| `output_question_key` | `'input'` |
| `output_answer_key` | `'output'` |

## 执行与返回

提取QA对

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[output_instruction_key, output_question_key, output_answer_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
