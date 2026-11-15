# CodeSandboxSampleEvaluator

[返回领域目录](index.md) · 评估与分类 / 代码

该算子在一个安全的沙箱环境中执行代码片段以验证其正确性。

输入参数：
- input_code_key: 包含待执行代码的字段名 (默认: 'generated_code')
输出参数：
- output_status_key: 用于存储执行状态 ('PASS' 或 'FAIL') 的字段名 (默认: 'sandbox_status')
- output_log_key: 用于存储执行日志或错误信息的字段名 (默认: 'sandbox_log')

## 导入与源码

```python
from dataflow.operators.code.eval.code_sandbox_sample_evaluator import CodeSandboxSampleEvaluator
```

源码：`dataflow/operators/code/eval/code_sandbox_sample_evaluator.py:15`；SHA-256：`8a947a20ac8d8d0e63086c8ce5ea787bcd7ef5f168fcddc6039c7630b1c3a8da`。
源码快照中的注册声明不代表运行环境已安装所有依赖。描述可能滞后于实现，参数默认值以以下源码签名为准。

## 调用签名

```python
CodeSandboxSampleEvaluator(language: str='python', timeout_length: int=15, use_process_isolation: bool=True)
run(storage: DataFlowStorage, input_key: str, output_status_key: str='sandbox_status', output_log_key: str='sandbox_log')
```

## 字段参数

字段名参数及其默认值如下；默认字符串是列名，不是样本内容。

| 参数 | 默认值 |
| --- | --- |
| `input_key` | 必填 |
| `output_status_key` | `'sandbox_status'` |
| `output_log_key` | `'sandbox_log'` |

## 执行与返回

Executes the sandbox validation process.

Args:
    storage: Data storage object
    input_key: Field name containing code snippets
    output_status_key: Field name for execution status
    output_log_key: Field name for execution logs

`run()` 的静态返回表达式（不同分支可能不同；不是 Storage 输出数据本身）：

- 未显式返回值。

## 依赖模块

源码 import 涉及的第三方模块（含可选/条件导入，不等同于 pip 包名）：

`pandas`, `python_executor`。

## 使用注意

在配置的代码沙箱内执行，记录测试结果、超时与错误；LLM 质量分不能替代执行正确性。
