# Speech2TextGenerator

[返回领域目录](index.md) · 生成与构造 / 语音

该算子用于将语音内容转录为文本。它接收语音文件路径或URL，使用大语言模型进行转录，并将转录结果保存到数据框中。
输入参数：
- llm_serving：LLM服务对象，需实现LLMServingABC接口
- system_prompt：系统提示词，用于定义模型行为，默认为'You are a helpful assistant'
- input_key：输入语音文件路径或URL的字段名，默认为'raw_content'
- output_key：输出转录文本的字段名，默认为'generated_content'
输出参数：
- 返回输出字段名，用于后续算子引用
- 在数据框中添加包含转录文本的新列

## 导入与源码

```python
from dataflow.operators.core_speech.generate.speech2text_generator import Speech2TextGenerator
```

源码：`dataflow/operators/core_speech/generate/speech2text_generator.py:16`；SHA-256：`b3fbc344614486acba2bf33a1c8808531b55d452b1af1946bbde655923e9c78f`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
Speech2TextGenerator(llm_serving: LLMServingABC, system_prompt: str='You are a helpful assistant')
run(storage: DataFlowStorage, input_key: str='raw_content', output_key: str='generated_content')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'raw_content'` |
| `output_key` | `'generated_content'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `output_key`
