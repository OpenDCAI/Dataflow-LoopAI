# PromptedEvaluator

[返回领域目录](index.md) · 评估与分类 / 通用文本与 QA / 检索

PromptedEvaluator：使用 LLM 根据系统提示词对数据质量进行评分，并将评分写回 DataFrame（同时通过 storage 持久化）。模型应只输出分数（整数）。
功能：对每行输入文本生成一个评分。
输入参数：
- llm_serving：LLM 服务对象，需实现 LLMServingABC 接口。
- system_prompt：系统提示词（默认：'Please evaluate the quality of this data on a scale from 1 to 5.'）。
- input_key：输入文本所在列名（默认：'raw_content'）。
- output_key：评分结果写入的列名（默认：'eval'）。
输出：
- 返回输出列名（用于后续算子引用），评分结果已写回并保存。

## 导入与源码

```python
from dataflow.operators.core_text.eval.prompted_eval import PromptedEvaluator
```

源码：`dataflow/operators/core_text/eval/prompted_eval.py:10`；SHA-256：`2116bd788af4d3058545212f3ad8080f02c70b4a9fe3c02ed66cf8a528f30285`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
PromptedEvaluator(llm_serving: LLMServingABC, system_prompt: str='Please evaluate the quality of this data on a scale from 1 to 5.')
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

评分不等于过滤；需要筛选时在评分后连接 GeneralFilter，解析失败不得当作合格分。
