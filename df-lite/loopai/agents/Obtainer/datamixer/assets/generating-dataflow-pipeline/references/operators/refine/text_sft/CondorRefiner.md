# CondorRefiner

[返回领域目录](index.md) · 清洗与改写 / 指令微调数据

两阶段优化指令回复质量：第一阶段调用API生成对回复的评论，第二阶段利用评论调用API改写回复，提升指令对质量。通过迭代优化提高问答对的整体质量。输入参数：
- llm_serving：LLM服务对象，需实现LLMServingABC接口
- input_instruction_key：输入指令字段名，默认为'instruction'
- input_output_key：输入回复字段名，默认为'output'
- prompt_template：提示词模板对象，用于定义提示结构
输出参数：
- 包含优化后回复的DataFrame
- 返回包含优化后回复字段名的列表，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.text_sft.refine.condor_refiner import CondorRefiner
```

源码：`dataflow/operators/text_sft/refine/condor_refiner.py:18`；SHA-256：`dd5b239f6e639b3ce5fb2d049b6a587fdb0c3f1ef0690fb89c43c73c5876f60d`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
CondorRefiner(llm_serving: LLMServingABC=None, prompt_template: Union[CondorRefinePrompt, DIYPromptABC]=None)
run(storage: DataFlowStorage, input_instruction_key: str='instruction', input_output_key: str='output')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_instruction_key` | `'instruction'` |
| `input_output_key` | `'output'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[input_output_key]`

## Prompt / 装饰器约束

```python
prompt_restrict(CondorRefinePrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
