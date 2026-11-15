# ExtractSmilesFromTextGenerator

[返回领域目录](index.md) · 生成与构造 / 化学文本与 SMILES

ExtractSmilesFromText 用于从 OCR 文本中抽取或解析化学分子的 SMILES 表达式。算子会根据给定的提示模板（prompt_template），结合文本内容和（可选的）单体缩写信息，调用大语言模型完成解析与结构化，并将结果以 JSON 格式写回到指定列。

输入参数：
- llm_serving：LLM 服务对象，需实现 LLMServingABC 接口
- prompt_template：提示词模板对象，用于构造模型输入
- input_content_key： OCR 文本的列名（默认 'text'）
- input_abbreviation_key：包含缩写/单体信息的列名（默认 'abbreviations'），可为空
- output_key：写回抽取结果的列名（默认 'synth_smiles'）

输出参数：
- DataFrame，其中 output_key 列为模型返回并经 JSON 解析后的 SMILES 结构
- 返回 output_key，供后续算子引用

备注：
- 模型输出会尝试解析为 JSON；若解析失败，将返回 [] 并记录失败次数。

## 导入与源码

```python
from dataflow.operators.chemistry.generate.extract_smiles_from_text_generator import ExtractSmilesFromTextGenerator
```

源码：`dataflow/operators/chemistry/generate/extract_smiles_from_text_generator.py:22`；SHA-256：`7cc9dce9b4713b50aaf6e51076238d7a5765654e57a9889a494254da197dfabd`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
ExtractSmilesFromTextGenerator(llm_serving: LLMServingABC, prompt_template: Union[ExtractSmilesFromTextPrompt, DIYPromptABC]=ExtractSmilesFromTextPrompt)
run(storage: DataFlowStorage, input_content_key: str='text', input_abbreviation_key: str='abbreviations', output_key: str='synth_smiles')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_content_key` | `'text'` |
| `input_abbreviation_key` | `'abbreviations'` |
| `output_key` | `'synth_smiles'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `None`
- `output_key`

## Prompt / 装饰器约束

```python
prompt_restrict(ExtractSmilesFromTextPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
