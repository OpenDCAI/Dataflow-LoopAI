# VQAFormatter

[返回领域目录](index.md) · 生成与构造 / PDF 与视觉问答

VQA提取器 - 将JSONL格式的视觉问答数据转换为ShareGPT多模态微调格式

核心功能:
从结构化的JSONL数据中提取 question/answer/solution 及内嵌图片路径，
输出符合 LLaMA-Factory ShareGPT 标准的 messages + images 格式。

初始化参数:
• output_json_file:       输出 JSON 文件路径（可选，不指定则只更新 DataFrame）
• image_placeholder:      图片占位符（默认: '<image>'）
运行参数:
• input_qa_item_key:     VQAn内容字段（默认: 'vqa_pair'）
• output_messages_key:    输出消息列字段名（默认: 'messages'）
• output_images_key:      输出图片列字段名（默认: 'images'）

输出格式 (ShareGPT):
  [{'messages': [{'role': 'user', 'content': '<image>...'},
                 {'role': 'assistant', 'content': '...'}],
    'images': ['path/to/img.jpg']}]

适用场景: 多模态VQA微调、数学解题模型训练（配合 LLaMA-Factory）

## 导入与源码

```python
from dataflow.operators.pdf2vqa.generate.vqa_formatter import VQAFormatter
```

源码：`dataflow/operators/pdf2vqa/generate/vqa_formatter.py:17`；SHA-256：`90452c6e5e388ec0fd6fbc3697f5c352a0ecff1fd938ef12b3be2fbf6939b882`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
VQAFormatter(output_json_file: Optional[str]=None, image_placeholder: str='<image>')
run(storage: DataFlowStorage, input_qa_item_key: Optional[str]=None, output_messages_key: str='messages', output_images_key: str='images') -> List[str]
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_qa_item_key` | `None` |
| `output_messages_key` | `'messages'` |
| `output_images_key` | `'images'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[output_messages_key, output_images_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
