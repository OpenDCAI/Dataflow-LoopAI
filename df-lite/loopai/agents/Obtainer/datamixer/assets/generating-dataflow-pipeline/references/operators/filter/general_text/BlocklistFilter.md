# BlocklistFilter

[返回领域目录](index.md) · 过滤与选样 / 通用文本质量与清洗

该算子使用特定语言的阻止列表进行文本过滤，支持可选的分词器进行单词级匹配。
输入参数：
- input_key：输入文本字段名，默认为'text'
- language：语言代码，默认为'zh'
- blocklist_dir：阻止列表文件目录，默认为'./blocklists/'
- threshold：匹配次数阈值，默认为1
- use_tokenizer：是否使用分词器，默认为True
- tokenizer：分词器对象，默认为None
输出参数：
- 过滤后的DataFrame，仅保留不包含阻止列表关键词的文本行
- 返回包含输入字段名的列表，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.general_text.filter.blocklist_filter import BlocklistFilter
```

源码：`dataflow/operators/general_text/filter/blocklist_filter.py:13`；SHA-256：`6a90bd97d305815d91a0957b4e075c2e184fae34339d48bf7f541878be00defc`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
BlocklistFilter(language: str='en', threshold: int=1, use_tokenizer: bool=False)
run(storage: DataFlowStorage, input_key: str, output_key: str='blocklist_filter_label')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'blocklist_filter_label'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`nltk`, `numpy`, `tqdm`。
