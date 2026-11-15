# UnifiedBenchDatasetEvaluator

[返回领域目录](index.md) · 评估与分类 / 通用文本与 QA / 检索

该算子用于统一 Bench 评测，支持多种任务范式并将评测结果写回 DataFrame，同时输出整体统计到 eval_result_path。

支持类型与默认 metric：
- key1_text_score：ppl
- key2_qa：math_verify（或 use_semantic_judge=True 时 semantic_judge）
- key2_q_ma：any_math_verify（多参考）
- key3_q_choices_a：ll_choice_acc（基于 loglikelihood；无 serving 接口时使用 HF forward 计算 ll）
- key3_q_choices_as：micro_f1（解析多选集合后计算）
- key3_q_a_rejected：pairwise_ll_winrate（基于 ll 比较 better vs rejected）

初始化参数：
- eval_result_path：统计结果落盘路径
- eval_type：评测类型（同上）
- llm_serving：可选；用于 semantic_judge 或提供模型路径信息以进行 PPL/LL 的 HF 计算
- prompt_template：提示模板对象（可选；需提供 build_prompt；默认使用 AnswerJudgePrompt）
- system_prompt：语义评测/judge 的系统提示词
- metric_type：可选；不传则使用 eval_type 的默认 metric
- use_semantic_judge：仅对 key2_qa 有效；是否使用语义评测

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
- input_pred_key：预测答案字段名（默认 generated_ans）

输出：
- output_eval_score_key（数值分数）
- output_eval_pred_key（解析后的预测）
- output_eval_valid_key（是否有效）
- output_eval_error_key（错误信息）
- 保存统计：total_samples/valid_samples/accuracy 或 ppl_mean 等到 eval_result_path
- 返回本次评测涉及/产出的列名列表

## 导入与源码

```python
from dataflow.operators.core_text.eval.unified_bench_dataset_evaluator import UnifiedBenchDatasetEvaluator
```

源码：`dataflow/operators/core_text/eval/unified_bench_dataset_evaluator.py:31`；SHA-256：`a06f70fac52f9e5287b70aa908852468aa0b945be79f4445cf91566a04878c7f`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
UnifiedBenchDatasetEvaluator(eval_result_path: Optional[str]=None, eval_type: Literal['key1_text_score', 'key2_qa', 'key2_q_ma', 'key3_q_choices_a', 'key3_q_choices_as', 'key3_q_a_rejected']='key2_qa', llm_serving: Optional[LLMServingABC]=None, prompt_template: Union[AnswerJudgePrompt, DIYPromptABC]=AnswerJudgePrompt, system_prompt: str='You are a helpful assistant specialized in evaluating answer correctness.', metric_type: Optional[str]=None, use_semantic_judge: bool=False)
run(storage: DataFlowStorage, input_text_key: Optional[str]=None, input_question_key: Optional[str]=None, input_target_key: Optional[str]=None, input_targets_key: Optional[str]=None, input_choices_key: Optional[str]=None, input_label_key: Optional[str]=None, input_labels_key: Optional[str]=None, input_better_key: Optional[str]=None, input_rejected_key: Optional[str]=None, input_context_key: Optional[str]=None, input_pred_key: str='generated_ans', output_eval_valid_key: str='eval_valid', output_eval_error_key: str='eval_error', output_eval_pred_key: str='eval_pred', output_eval_score_key: str='eval_score') -> List[str]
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
| `input_pred_key` | `'generated_ans'` |
| `output_eval_valid_key` | `'eval_valid'` |
| `output_eval_error_key` | `'eval_error'` |
| `output_eval_pred_key` | `'eval_pred'` |
| `output_eval_score_key` | `'eval_score'` |

## 执行与返回

字段列名通过 input_xxx_key 显式传入（未传默认 None）：
  - key1_text_score: input_text_key
  - key2_qa: input_question_key + input_target_key
  - key2_q_ma: input_question_key + input_targets_key
  - key3_q_choices_a: input_question_key + input_choices_key + input_label_key
  - key3_q_choices_as: input_question_key + input_choices_key + input_labels_key
  - key3_q_a_rejected: input_question_key + input_better_key + input_rejected_key

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `required`
- `[text_col, output_eval_score_key, output_eval_valid_key, output_eval_error_key]`
- `[question_col, target_col, input_pred_key, output_eval_score_key, output_eval_valid_key, output_eval_error_key]`
- `[question_col, targets_col, input_pred_key, output_eval_score_key, output_eval_valid_key, output_eval_error_key]`
- `[question_col, choices_col, label_col, output_eval_score_key, output_eval_valid_key, output_eval_error_key]`
- `[question_col, choices_col, labels_col, input_pred_key, output_eval_score_key, output_eval_valid_key, output_eval_error_key]`
- `required + [output_eval_score_key, output_eval_valid_key, output_eval_error_key]`
- `[output_eval_valid_key, output_eval_error_key, input_pred_key, output_eval_score_key]`

## Prompt / 装饰器约束

```python
prompt_restrict(AnswerJudgePrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`math_verify`, `numpy`, `pandas`, `torch`, `transformers`。
