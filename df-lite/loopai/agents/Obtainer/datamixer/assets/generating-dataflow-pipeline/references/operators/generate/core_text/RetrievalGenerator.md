# RetrievalGenerator

[返回领域目录](index.md) · 生成与构造 / 通用文本与 QA / 检索

根据知识库内容和输入文本生成回答。

功能说明：
- 利用LightRAG提取的知识库来辅助生成回答。输入要求：

__init__函数参数：
- llm_serving: LightRAGServing实例，需要先创建实例并导入文件
- system_prompt: 系统prompt(默认：'You are a helpful agent.')
run输入参数：
- storage: 存储文本、LLM回答的DataFlowStorage实例
- input_key: 提供的文本内容列名(默认：'raw_content')
- output_key: 生成的回答列名(默认：'generated_content')
输出：在storage中添加的回答列名

## 导入与源码

```python
from dataflow.operators.core_text.generate.retrieval_generator import RetrievalGenerator
```

源码：`dataflow/operators/core_text/generate/retrieval_generator.py:11`；SHA-256：`2696d53568885d4a3bf77f0ea4da3b613d3f5d1852f520f5af760bcbd810efa5`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
RetrievalGenerator(llm_serving: LightRAGServing, system_prompt: str='You are a helpful agent.')
async run(storage: DataFlowStorage, input_key: str='raw_content', output_key: str='generated_content')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'raw_content'` |
| `output_key` | `'generated_content'` |

## 执行与返回

异步执行：使用 `await operator.run(...)`。

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `None`
- `output_key`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。

## 使用注意

run 是异步方法，必须 await；检索服务初始化、索引与文档标识应在 trial 中验证。
