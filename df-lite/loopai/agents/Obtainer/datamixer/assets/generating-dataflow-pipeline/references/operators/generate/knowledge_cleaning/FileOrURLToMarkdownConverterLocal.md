# FileOrURLToMarkdownConverterLocal

[返回领域目录](index.md) · 生成与构造 / 文档解析与知识清洗

mineru_backend sets the backend engine for MinerU. Options include:
- "pipeline": Traditional pipeline processing (MinerU1)
- "vlm-sglang-engine": New engine based on multimodal language models (MinerU2) (default recommended)
Choose the appropriate backend based on your needs.  Defaults to "vlm-sglang-engine".
For more details, refer to the MinerU GitHub: https://github.com/opendatalab/MinerU.

## 导入与源码

```python
from dataflow.operators.knowledge_cleaning.generate.mineru_operators import FileOrURLToMarkdownConverterLocal
```

源码：`dataflow/operators/knowledge_cleaning/generate/mineru_operators.py:325`；SHA-256：`5bbd9e607c95053f268c48c2462c0bb6714e85ba59529d8dc8bbffddbd5e12cb`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
FileOrURLToMarkdownConverterLocal(intermediate_dir: str='intermediate', mineru_backend: str='vlm-auto-engine', mineru_source: str='local', mineru_model_path: str=None, mineru_download_model_type: str='vlm')
run(storage: DataFlowStorage, input_key: str='source', output_key: str='text_path')
```

`run()` 继承自同模块的 `MinerUABC`。

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | `'source'` |
| `output_key` | `'text_path'` |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `out_path`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`flash_mineru`, `mineru`, `requests`, `tqdm`, `trafilatura`。
