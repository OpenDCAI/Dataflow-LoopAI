# BenchAnswerGenerator

[返回领域目录](index.md) · 生成与构造 / 通用文本与 QA / 检索

该算子用于 bench 评测的统一答案生成，根据 eval_type + keys_map 从 DataFrame 取字段构造 prompt 并批量调用 LLM 生成答案。
对于默认不需要生成的类型会跳过生成（可用 force_generate 强制）。

初始化参数：
- eval_type：评测类型（key1_text_score / key2_qa / key2_q_ma / key3_q_choices_a / key3_q_choices_as / key3_q_a_rejected）
- llm_serving：LLM 服务对象（需提供 generate_from_input）
- prompt_template：提示模板对象（可选，需提供 build_prompt；否则使用内置 fallback 模板）
- system_prompt：系统提示词
- allow_overwrite：输出列已存在时是否允许覆盖
- force_generate：是否强制对可生成类型都生成

运行参数：
- storage：DataFlowStorage
- input_text_key：文本列名（key1_text_score）
- input_question_key：问题列名（key2/key3）
- input_target_key：单个参考答案列名（key2_qa）
- input_targets_key：多个参考答案列名（key2_q_ma）
- input_choices_key：选项列名（key3_q_choices_a/key3_q_choices_as）
- input_label_key：单个标签列名（key3_q_choices_a）
- input_labels_key：多个标签列名（key3_q_choices_as）
- input_better_key：优选答案列名（key3_q_a_rejected）
- input_rejected_key：劣选答案列名（key3_q_a_rejected）
- input_context_key：可选，上下文字段名
- output_key：生成结果列名（默认 generated_ans）

输出：
- 写回 DataFrame 的 output_key 列（若跳过生成则不写）
- 返回新增/写入的列名列表（通常为 [output_key] 或 []）

## 导入与源码

```python
from dataflow.operators.core_text.generate.bench_answer_generator import BenchAnswerGenerator
```

源码：`dataflow/operators/core_text/generate/bench_answer_generator.py:21`；SHA-256：`9b3b29c44c60d71510f88b0f19e964339806fc29bd0fd91ff16c97072219e09a`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
BenchAnswerGenerator(eval_type: Literal['key1_text_score', 'key2_qa', 'key2_q_ma', 'key3_q_choices_a', 'key3_q_choices_as', 'key3_q_a_rejected']='key2_qa', llm_serving: LLMServingABC=None, prompt_template: Union[FormatStrPrompt, DIYPromptABC]=FormatStrPrompt, system_prompt: str='You are a helpful assistant specialized in generating answers to questions.', allow_overwrite: bool=False, force_generate: bool=False)
run(storage: DataFlowStorage, input_text_key: Optional[str]=None, input_question_key: Optional[str]=None, input_target_key: Optional[str]=None, input_targets_key: Optional[str]=None, input_choices_key: Optional[str]=None, input_label_key: Optional[str]=None, input_labels_key: Optional[str]=None, input_better_key: Optional[str]=None, input_rejected_key: Optional[str]=None, input_context_key: Optional[str]=None, output_key: str='generated_ans') -> List[str]
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_text_key` | `None` |
| `input_question_key` | `None` |
| `input_target_key` | `None` |
| `input_targets_key` | `None` |
| `input_choices_key` | `None` |
| `input_label_key` | `None` |
| `input_labels_key` | `None` |
| `input_better_key` | `None` |
| `input_rejected_key` | `None` |
| `input_context_key` | `None` |
| `output_key` | `'generated_ans'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[]`
- `[output_key]`

## Prompt / 装饰器约束

```python
prompt_restrict(FormatStrPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`, `pandas`。
