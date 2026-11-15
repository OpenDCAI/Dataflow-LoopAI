# FileOrURLToMarkdownConverterAPI

[返回领域目录](index.md) · 生成与构造 / 文档解析与知识清洗

文件/URL 转 Markdown（MinerU API 版）：批量将输入源转换为 Markdown，并把生成的 Markdown 路径回写到 DataFrame。

功能说明：
1) 自动识别输入类型（本地路径或 URL）：
   - URL：若为 PDF（Content-Type=application/pdf）会先下载到 raw/crawled/ 下再解析；否则按网页(HTML/XML)抓取正文转 Markdown。
   - 本地文件：支持 PDF/图片(png/jpg/jpeg/webp/gif)、HTML/XML、TXT/MD；TXT/MD 直接透传。
2) PDF/图片：通过 MinerU 官方 API 批量解析，输出 Markdown 到 intermediate_dir。
3) HTML/XML：使用 trafilatura 抽取正文并输出 Markdown 到 intermediate_dir。

初始化参数（__init__）：
- intermediate_dir: 中间产物目录，保存生成的 Markdown（默认 intermediate）
- mineru_backend: MinerU API 的 model_version（默认 vlm；可按后端/版本配置）
- api_key: MinerU API Key；不传则读取环境变量 MINERU_API_KEY

运行参数（run）：
- storage: DataFlowStorage，需包含 dataframe
- input_key: 输入字段名，单元格为本地路径或 URL（默认 source）
- output_key: 输出字段名，写入对应行的 Markdown 文件路径（默认 text_path）

输出：
- 返回 storage.write(...) 的结果路径；并在 dataframe[output_key] 写入解析后的 Markdown 路径（失败为空字符串）。

## 导入与源码

```python
from dataflow.operators.knowledge_cleaning.generate.mineru_operators import FileOrURLToMarkdownConverterAPI
```

源码：`dataflow/operators/knowledge_cleaning/generate/mineru_operators.py:200`；SHA-256：`5bbd9e607c95053f268c48c2462c0bb6714e85ba59529d8dc8bbffddbd5e12cb`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
FileOrURLToMarkdownConverterAPI(intermediate_dir: str='intermediate', mineru_backend: str='vlm', api_key: str=None)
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
