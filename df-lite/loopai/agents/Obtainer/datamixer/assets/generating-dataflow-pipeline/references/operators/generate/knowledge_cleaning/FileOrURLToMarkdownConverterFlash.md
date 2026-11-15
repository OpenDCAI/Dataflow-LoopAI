# FileOrURLToMarkdownConverterFlash

[返回领域目录](index.md) · 生成与构造 / 文档解析与知识清洗

文件/URL 转 Markdown（FlashMinerU 加速版）：使用 FlashMinerU 引擎批量解析 PDF/图片为 Markdown，并把生成的 Markdown 路径回写到 DataFrame。

功能说明：
1) 自动识别输入类型（本地路径或 URL）：
   - URL：若为 PDF（Content-Type=application/pdf）会先下载到 raw/crawled/ 下再解析；否则按网页(HTML/XML)抓取正文转 Markdown。
   - 本地文件：支持 PDF/图片(png/jpg/jpeg/webp/gif)、HTML/XML、TXT/MD；TXT/MD 直接透传。
2) PDF/图片：调用 FlashMinerU 的 MineruEngine 批量运行解析。
   - 解析后 Markdown 统一落盘到 intermediate_dir，并按 FlashMinerU 的目录结构组织。
   - 本实现会将引擎返回的 md 文件名映射回对应 dataframe 行，并构造最终 md 绝对路径。
3) HTML/XML：使用 trafilatura 抽取正文并输出 Markdown 到 intermediate_dir。

初始化参数（__init__）：
- intermediate_dir: 中间产物目录（默认 intermediate）
- mineru_model_path: FlashMinerU 使用的模型路径（必填；如 MinerU2.5-xxx 权重目录）
- batch_size: 批处理大小（默认 4）
- replicas: 引擎副本数（默认 1）
- num_gpus_per_replica: 每个副本占用 GPU 数（默认 1）
- engine_gpu_util_rate_to_ray_cap: Ray 资源利用率上限系数（默认 0.9）

运行参数（run）：
- storage: DataFlowStorage，需包含 dataframe
- input_key: 输入字段名（默认 source），值为本地路径或 URL
- output_key: 输出字段名（默认 text_path），写入对应行的 Markdown 文件路径

环境依赖：
- 需安装 flash_mineru 并具备可用 GPU/模型文件；未安装会直接抛错。

输出：
- 返回 storage.write(...) 的结果路径；并在 dataframe[output_key] 写入解析后的 Markdown 路径（失败为空字符串）。

## 导入与源码

```python
from dataflow.operators.knowledge_cleaning.generate.mineru_operators import FileOrURLToMarkdownConverterFlash
```

源码：`dataflow/operators/knowledge_cleaning/generate/mineru_operators.py:493`；SHA-256：`5bbd9e607c95053f268c48c2462c0bb6714e85ba59529d8dc8bbffddbd5e12cb`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
FileOrURLToMarkdownConverterFlash(intermediate_dir: str='intermediate', mineru_model_path=None, batch_size: int=4, replicas: int=1, num_gpus_per_replica: float=1, engine_gpu_util_rate_to_ray_cap: float=0.9)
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
