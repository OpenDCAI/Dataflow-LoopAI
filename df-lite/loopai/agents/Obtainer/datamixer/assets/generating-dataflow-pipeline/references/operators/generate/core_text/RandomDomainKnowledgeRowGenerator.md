# RandomDomainKnowledgeRowGenerator

[返回领域目录](index.md) · 生成与构造 / 通用文本与 QA / 检索

RandomDomainKnowledgeRowGenerator算子用于结合提示模板(prompt_template)与LLM服务对象(llm_serving)，批量生成与指定领域相关的文本内容。

功能说明：
- 结合SFTFromScratchGeneratorPrompt模板，根据domain_keys随机选择领域并生成内容；
- 当输入DataFrame为空时，可通过generation_num参数控制生成样本数量；
- 生成的文本结果将写入指定字段(output_key)，并返回该字段名供后续算子使用。

参数说明：
- llm_serving：LLM服务对象，需实现LLMServingABC接口；
- prompt_template：提示模板实例，需为SFTFromScratchGeneratorPrompt类型；
- storage：DataFlowStorage对象，用于读取与写入数据；
- output_key：生成结果写入的字段名，默认为'generated_content'；
- generation_num：生成内容数量，默认为1；
- domain_keys：指定或限制生成内容所属领域。

输出说明：
- 返回值：输出字段名(output_key)，供后续算子引用；
- 同时将包含生成内容的新DataFrame写回至存储。

## 导入与源码

```python
from dataflow.operators.core_text.generate.random_domain_knowledge_row_generator import RandomDomainKnowledgeRowGenerator
```

源码：`dataflow/operators/core_text/generate/random_domain_knowledge_row_generator.py:17`；SHA-256：`d8888f1cd9ba5c4ae15b20768112f64edf720c5b200a4f820139245cb008bc4b`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
RandomDomainKnowledgeRowGenerator(llm_serving: LLMServingABC, generation_num: int, domain_keys: str, prompt_template: Union[SFTFromScratchGeneratorPrompt, DIYPromptABC]=None)
run(storage: DataFlowStorage, output_key: str='generated_content')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `output_key` | `'generated_content'` |

## 执行与返回

主流程：基于输入数据和提示词生成文本内容。

参数说明：
- storage: DataFlowStorage对象，用于读写数据；
- output_key: 输出字段名，默认为'generated_content'；
- generation_num: 生成内容的数量，默认为1；

返回：
- 输出字段名（output_key），供后续算子引用。

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `None`
- `output_key`

## Prompt / 装饰器约束

```python
prompt_restrict(SFTFromScratchGeneratorPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
