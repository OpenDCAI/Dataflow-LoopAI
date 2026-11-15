# AlpagasusSampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 指令微调数据

通过调用GPT评估指令的质量，返回一个质量得分，得分越高表明指令的质量越高。
输入参数：
- llm_serving：LLM服务对象，需实现LLMServingABC接口
- dimension：评估维度，默认为'quality'
- input_instruction_key：指令字段名
- input_input_key：输入文本字段名
- input_output_key：输出文本字段名
- output_key：输出得分字段名，默认'AlpagasusScore'
输出参数：
- 包含评估得分的DataFrame

## 导入与源码

```python
from dataflow.operators.text_sft.eval.alpagasus_sample_evaluator import AlpagasusSampleEvaluator
```

源码：`dataflow/operators/text_sft/eval/alpagasus_sample_evaluator.py:14`；SHA-256：`72b1e82e0b9757ae5e0d7b851d8eb4ce5d2e7662dc98b92f0ddb7440f9a7f5c3`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
AlpagasusSampleEvaluator(llm_serving: LLMServingABC=None, dimension: str='quality')
run(storage: DataFlowStorage, input_instruction_key: str, input_input_key: str, input_output_key: str, output_key: str='AlpagasusScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_instruction_key` | 必填 |
| `input_input_key` | 必填 |
| `input_output_key` | 必填 |
| `output_key` | `'AlpagasusScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## Prompt / 装饰器约束

```python
prompt_restrict(AlpagasusPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
