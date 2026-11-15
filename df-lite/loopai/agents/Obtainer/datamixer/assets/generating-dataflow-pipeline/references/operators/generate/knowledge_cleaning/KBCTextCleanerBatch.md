# KBCTextCleanerBatch

[返回领域目录](index.md) · 生成与构造 / 文档解析与知识清洗

知识清洗算子：对原始知识内容进行标准化处理，包括HTML标签清理、特殊字符规范化、链接处理和结构优化，提升RAG知识库的质量。主要功能：
1. 移除冗余HTML标签但保留语义化标签
2. 标准化引号/破折号等特殊字符
3. 处理超链接同时保留文本
4. 保持原始段落结构和代码缩进
5. 确保事实性内容零修改

## 导入与源码

```python
from dataflow.operators.knowledge_cleaning.generate.kbc_text_cleaner_batch import KBCTextCleanerBatch
```

源码：`dataflow/operators/knowledge_cleaning/generate/kbc_text_cleaner_batch.py:20`；SHA-256：`802facb697b69d89192b41ec830d306343eb0618660ab0f155af11515e81faab`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
KBCTextCleanerBatch(llm_serving: LLMServingABC, lang='en', prompt_template: Union[KnowledgeCleanerPrompt, DIYPromptABC]=None)
run(storage: DataFlowStorage, input_key: str='chunk_path', output_key: str='cleaned_chunk_path')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'chunk_path'` |
| `output_key` | `'cleaned_chunk_path'` |

## 执行与返回

Runs the knowledge cleaning process, reading from the input key and saving results to output key.

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[output_key]`

## Prompt / 装饰器约束

```python
prompt_restrict(KnowledgeCleanerPrompt)
```

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
