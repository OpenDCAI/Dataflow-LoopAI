# GeneralFilter

[返回领域目录](index.md) · 过滤与选样 / 通用文本与 QA / 检索

该算子支持通过多个自定义函数对 DataFrame 进行灵活过滤。

每条过滤规则是一个函数（例如 lambda 表达式），接受一个 DataFrame 并返回一个布尔类型的 Series，用于指定保留哪些行。

输入参数：
- filter_rules：一个函数列表，每个函数形式为 lambda df: ...，需返回一个与 df 长度一致的布尔 Series。所有规则之间采用与（AND）关系组合。

示例：
  - lambda df: df['score'] > 0.5
  - lambda df: df['label'].isin(['A', 'B'])

## 导入与源码

```python
from dataflow.operators.core_text.filter.general_filter import GeneralFilter
```

源码：`dataflow/operators/core_text/filter/general_filter.py:8`；SHA-256：`707266366122e47b85e9f2a6874e1fcf5f833690535428a4f567593b54b8aeb7`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
GeneralFilter(filter_rules: list)
run(storage: DataFlowStorage)
```

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `''`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`。

## 使用注意

每个规则接收整个 DataFrame 并返回同长度 bool Series，所有规则按 AND 组合；不是逐行 lambda，也不会生成评分列。
