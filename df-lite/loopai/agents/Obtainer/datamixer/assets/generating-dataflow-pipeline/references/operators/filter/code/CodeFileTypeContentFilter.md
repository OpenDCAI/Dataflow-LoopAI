# CodeFileTypeContentFilter

[返回领域目录](index.md) · 过滤与选样 / 代码

基于文件类型和内容特征直接过滤代码样本，针对不同文件格式应用特定规则。

过滤规则：
- Text/JSON/YAML/Graphviz文件：行数 > 512 行
- HTML文件：可见文本长度 < 100字符 或 可见文本比例 < 20%
- Text文件：文件名不符合文档规范（非readme/notes/todo等）

输入参数：
- input_key: 输入字段名（需要包含'filetype'、'filename'、'line_count'等列）
- output_key: 输出标签字段名 (默认: 'file_type_content_filter_label')

输出参数：
- 过滤后的DataFrame，仅保留符合文件类型规则的样本
- 返回包含输出标签字段名的列表

## 导入与源码

```python
from dataflow.operators.code.filter.code_file_type_content_filter import CodeFileTypeContentFilter
```

源码：`dataflow/operators/code/filter/code_file_type_content_filter.py:10`；SHA-256：`5d65514e6d3de123d07a309ec6dee0437acd100416a360e9f842284918f49f29`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
CodeFileTypeContentFilter()
run(storage: DataFlowStorage, input_key: str, output_key: str='file_type_content_filter_label') -> List[str]
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'file_type_content_filter_label'` |

## 执行与返回

Execute file type filtering operation.

Args:
    storage: Data storage object
    input_key: Key name for input data
    output_key: Key name for output label

Returns:
    List[str]: List containing output key name

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。
