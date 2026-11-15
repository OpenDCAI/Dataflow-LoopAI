# NERRefiner

[返回领域目录](index.md) · 清洗与改写 / 通用文本质量与清洗

使用命名实体识别（NER）技术识别并屏蔽文本中的特定实体。使用spaCy的'en_core_web_sm'模型识别实体，并将其替换为对应的实体类型标签。输入参数：
- input_key：输入文本字段名
输出参数：
- 包含实体屏蔽后文本的DataFrame
- 返回输入字段名，用于后续算子引用

## 导入与源码

```python
from dataflow.operators.general_text.refine.ner_refiner import NERRefiner
```

源码：`dataflow/operators/general_text/refine/ner_refiner.py:46`；SHA-256：`516d7487eca4de2cd9772d27bde3ac9236e1b086ea7b8a5be6b5ad64466253af`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
NERRefiner()
run(storage: DataFlowStorage, input_key: str)
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `[self.input_key]`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`spacy`, `tqdm`。
