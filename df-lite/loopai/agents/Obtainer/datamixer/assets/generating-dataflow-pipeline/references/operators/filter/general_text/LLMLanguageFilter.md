# LLMLanguageFilter

[返回领域目录](index.md) · 过滤与选样 / 通用文本质量与清洗

Operator for filtering text based on language using LLM.
Argument allowed_languages is a list of allowed languages, using the ISO 639-1 two-letter language code to specify the language (for example, 'en' for English, 'zh' for Chinese, etc.).

## 导入与源码

```python
from dataflow.operators.general_text.filter.llm_language_filter import LLMLanguageFilter
```

源码：`dataflow/operators/general_text/filter/llm_language_filter.py:10`；SHA-256：`e56fe6d782e3d2d10aeb3323f524d72423ca2f9b2350f25cec17bfa7e09b3379`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
LLMLanguageFilter(llm_serving: LLMServingABC=None, allowed_languages: list[str]=['en'])
run(storage: DataFlowStorage, input_key: str, output_key: str='language_label')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'language_label'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `dataframe`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`numpy`, `tqdm`。
