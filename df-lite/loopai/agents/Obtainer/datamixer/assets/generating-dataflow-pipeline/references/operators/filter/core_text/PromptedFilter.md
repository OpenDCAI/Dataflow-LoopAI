# PromptedFilter

[返回领域目录](index.md) · 过滤与选样 / 通用文本与 QA / 检索

PromptedFilter 使用内置的 PromptedEvaluator 对输入数据进行数值化打分，并根据指定的分数区间（min_score 到 max_score，闭区间）筛选出符合条件的样本。默认情况下打分范围是 1–5，但用户可以通过 system_prompt 自定义其他评分规则。

输入参数：
- llm_serving：LLM 服务对象，需实现 LLMServingABC 接口
- system_prompt：系统提示词，定义评估规范（可选，默认 'Please evaluate the quality of this data on a scale from 1 to 5.'）
- input_key：待评估文本所在列名（默认 'raw_content'）
- output_key：写回打分结果的列名（默认 'eval'，若已存在将被覆盖）
- min_score：筛选的最小分（默认 5）
- max_score：筛选的最大分（默认 5）

输出参数：
- 过滤后的 DataFrame（仅保留分数位于 [min_score, max_score] 的行）
- 返回 output_key 以供后续算子引用

备注：
- 默认打分区间是 1–5，但可根据实际 prompt 改变。

## 导入与源码

```python
from dataflow.operators.core_text.filter.prompted_filter import PromptedFilter
```

源码：`dataflow/operators/core_text/filter/prompted_filter.py:11`；SHA-256：`dbd9980af4caa67b4dda3d0746c17e3e2c046c2d6399a1c5d4baf7be99871d08`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
PromptedFilter(llm_serving: LLMServingABC, system_prompt: str='Please evaluate the quality of this data on a scale from 1 to 5.', min_score=1, max_score=5)
run(storage: DataFlowStorage, input_key: str='raw_content', output_key: str='eval')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'raw_content'` |
| `output_key` | `'eval'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `output_key`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。

## 使用注意

仅接收一个 input_key；多字段先组合 payload。评估最终答案时 payload 包含问题、候选答案及可用验证依据；阈值决定哪些行保留。
