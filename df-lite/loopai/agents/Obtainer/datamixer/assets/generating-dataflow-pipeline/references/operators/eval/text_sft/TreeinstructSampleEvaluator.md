# TreeinstructSampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 指令微调数据

通过生成语法树的节点数来衡量指令复杂性，节点越多表示指令越复杂。
输入参数：
- llm_serving：LLM服务对象，需实现LLMServingABC接口
- input_instruction_key：指令字段名
- output_key：输出得分字段名，默认'TreeinstructScore'
输出参数：
- 包含指令复杂性得分的DataFrame

## 导入与源码

```python
from dataflow.operators.text_sft.eval.treeinstruct_sample_evaluator import TreeinstructSampleEvaluator
```

源码：`dataflow/operators/text_sft/eval/treeinstruct_sample_evaluator.py:15`；SHA-256：`ab6abf330b6cf3a3ccdd337b1361be2d331205df94099b14ff487d6078c225b7`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
TreeinstructSampleEvaluator(llm_serving: LLMServingABC=None)
run(storage: DataFlowStorage, input_instruction_key: str, output_key: str='TreeinstructScore')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_instruction_key` | 必填 |
| `output_key` | `'TreeinstructScore'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## Prompt / 装饰器约束

```python
prompt_restrict(TreeinstructPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
