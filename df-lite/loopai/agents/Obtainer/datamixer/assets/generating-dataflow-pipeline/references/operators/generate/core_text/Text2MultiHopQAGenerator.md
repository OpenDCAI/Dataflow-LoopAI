# Text2MultiHopQAGenerator

[返回领域目录](index.md) · 生成与构造 / 通用文本与 QA / 检索

A processor for generating multi-hop question-answer pairs from user
data.

This class handles the processing of text data to generate multi-hop
question-answer pairs using either an AI model or rule-based approaches.
It manages the entire pipeline from text preprocessing to dataset curation.

## 导入与源码

```python
from dataflow.operators.core_text.generate.text2multihopqa_generator import Text2MultiHopQAGenerator
```

源码：`dataflow/operators/core_text/generate/text2multihopqa_generator.py:23`；SHA-256：`2d2fa79a66a209de953d843328ee093fe3ce18c3fb6242fa4cd5bd04f52df4b6`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
Text2MultiHopQAGenerator(llm_serving: LLMServingABC, seed: int=0, lang='en', prompt_template: Union[Text2MultiHopQAGeneratorPrompt, DIYPromptABC]=None, num_q=5)
run(storage: DataFlowStorage=None, input_key: str='cleaned_chunk', output_key: str='QA_pairs', output_meta_key: str='QA_metadata')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'cleaned_chunk'` |
| `output_key` | `'QA_pairs'` |
| `output_meta_key` | `'QA_metadata'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[output_key]`

## Prompt / 装饰器约束

```python
prompt_restrict(Text2MultiHopQAGeneratorPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`, `tqdm`。

## 使用注意

QA_pairs 是嵌套 dict 列表，question/answer 不是独立列。逐 QA 评估前先展开；num_q 是保留上限。输入清洗阈值与嵌套输出见源码。
