# LineStartWithBulletpointFilter

[返回领域目录](index.md) · 过滤与选样 / 通用文本质量与清洗

该算子用于检测并过滤以各种项目符号符号开头的文本行，使用Unicode字符匹配结合比率阈值进行过滤。
初始化参数：
- threshold：以项目符号开头的行数比率阈值，默认为0.9
运行参数：
- storage：DataFlowStorage对象
- input_key：输入文本字段名
- output_key：输出标签字段名，默认为'line_start_with_bullet_point_filter_label'
返回值：
- 包含output_key的列表

## 导入与源码

```python
from dataflow.operators.general_text.filter.rule_based_filter import LineStartWithBulletpointFilter
```

源码：`dataflow/operators/general_text/filter/rule_based_filter.py:1371`；SHA-256：`ca08cf53e29e680f67beb267f239552114a69484f2c4d4465fda2f34290cea3e`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
LineStartWithBulletpointFilter(threshold: float=0.9)
run(storage: DataFlowStorage, input_key: str, output_key: str='line_start_with_bullet_point_filter_label')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_key` | `'line_start_with_bullet_point_filter_label'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.output_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`nltk`, `numpy`, `tqdm`。
