# MMDDatasetEvaluator

[返回领域目录](index.md) · 评估与分类 / 指令微调数据

使用最大均值差异 (MMD) 方法评估两个数据集之间的分布差异。
通过将文本嵌入到高维空间并计算核函数差异，量化评估数据集与参考数据集的分布偏移程度。
输入参数：
- ref_frame: 参考数据集 (DataFlowStorage)，作为分布比较的基准
- max_sample_num: 最大采样数，默认 5000
- shuffle_seed: 随机种子，默认 42
- ref_instruction_key: 参考集中指令字段名，默认 'input'
- ref_output_key: 参考集中输出字段名，默认 'output'
- kernel_type: 核函数类型，当前仅支持 'RBF'
- rbf_sigma: RBF 核带宽参数，默认 1.0
- embedding_type: 嵌入模型类型，可选 'sentence_transformers' 或 'vllm'
- embedding_model_name: 嵌入模型名称（必填）
- st_device/st_batch_size: SentenceTransformers 设备与批次大小
- vllm_*: vLLM 相关配置参数
- cache_type: 缓存类型，可选 'redis' 或 'none'
输出参数：
- MMDScore: MMD 距离值（越小表示分布越接近）
- MMDMeta: 包含计算细节的元数据字典

## 导入与源码

```python
from dataflow.operators.text_sft.eval.mmd_dataset_evaluator import MMDDatasetEvaluator
```

源码：`dataflow/operators/text_sft/eval/mmd_dataset_evaluator.py:14`；SHA-256：`3346b7e01807c1a2dca463a3564d8df824ab65a63cd787b3a8469f1007710246`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
MMDDatasetEvaluator(ref_frame: DataFlowStorage, *, max_sample_num: int=5000, shuffle_seed: int=42, ref_instruction_key: str='input', ref_output_key: str='output', kernel_type: Literal['RBF']='RBF', bias: bool=True, rbf_sigma: float=1.0, embedding_type: Literal['vllm', 'sentence_transformers']='sentence_transformers', embedding_model_name: str | None=None, st_device: str='cuda', st_batch_size: int=32, st_normalize_embeddings: bool=True, vllm_max_num_seqs: int=128, vllm_gpu_memory_utilization: float=0.9, vllm_tensor_parallel_size: int=1, vllm_pipeline_parallel_size: int=1, vllm_truncate_max_length: int=40960, cache_type: Literal['redis', 'none']='none', redis_url: str='redis://127.0.0.1:6379', max_concurrent_requests: int=50, redis_db: int=0, cache_model_id: str | None=None)
run(storage: DataFlowStorage, input_instruction_key: str, input_output_key: str) -> tuple[float, dict[str, Any]]
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_instruction_key` | 必填 |
| `input_output_key` | 必填 |

## 执行与返回

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- `(mmd_value, mmd_meta)`

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`distflow`, `pandas`。
