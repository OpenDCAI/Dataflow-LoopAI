# LanguageFilter

[返回领域目录](index.md) · 过滤与选样 / 通用文本质量与清洗

使用FastText语言识别模型过滤数据。下载并加载预训练的FastText语言识别模型，检查文本的语言是否在允许的语言列表中。
输入参数：
- allowed_languages：允许的语言标签列表
- model_cache_dir：模型缓存目录路径
输出参数：
- 过滤后的DataFrame，仅保留语言在允许列表中的文本
- 返回包含语言标签字段名的列表

## 导入与源码

```python
from dataflow.operators.general_text.filter.language_filter import LanguageFilter
```

源码：`dataflow/operators/general_text/filter/language_filter.py:11`；SHA-256：`18551b98867a07b7e31c8b5b8d204c0c99dd98c0db9fb0e96f65e595e158386d`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
LanguageFilter(allowed_languages: list, model_cache_dir: str=None)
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

- `[self.output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`fasttext`, `huggingface_hub`, `numpy`, `tqdm`。
