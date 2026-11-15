# DF Lite

一个外层 Codex 调度闭环，五个 Codex CLI MCP worker 执行任务。

```text
外层 Codex（goal / loopai-loop skill）
  Judger 基线 → Analyzer 诊断
                    ↓
  Obtainer 调度 skill：Acquisition → BGE 召回/去污染 → DataFlow 试跑评审
                    ↓
  外层全量 chunk → L4 入湖 → recipe 导出/snapshot
                    ↓
  Trainer → checkpoint → Judger 复评 → Analyzer 对比 → 下一轮/结束
```

已有 Analyzer 产物时，从数据流程开始。纯数据目标可以跳过评测和训练。
Acquisition 和 DataFlow 是两种 worker；Obtainer 是外层 skill。

## 启动

使用项目独立环境，安装本目录；不要与父项目的 `loopai` 同时放入 PYTHONPATH。

```bash
cd /absolute/path/to/df-lite
python -m pip install -e .
STARTER_CONFIG=/absolute/path/to/starter.yaml \
LOOPAI_CODEX_CLI=/absolute/path/to/codex \
python -m loopai.mcp.server --jobs-dir /absolute/path/to/jobs
```

默认 stdio，也支持 `--transport streamable-http --host 127.0.0.1 --port 8765`
（端点 `/mcp`）。可用 `loopai-{acquisition,dataflow,analyzer,judger,trainer}-mcp`
分别启动服务；通常只连接统一服务即可。

将 `skills/loopai-loop` 和 `skills/obtainer` 提供给外层 Codex，保留该目录布局以便
读取相对链接。五个职责 skill 由 MCP 自动安装进各自 job 的 CODEX_HOME。
主调度器无需预加载全部 worker prompt。

模型池见 [配置示例](examples/starter.example.yaml)。只在运行环境中提供密钥；不要
把实际 starter.yaml 放入分发包。embedding 默认统一使用 `system.model.embedding`。
`api_key` 支持 `env:变量名` 或 `file:/绝对路径`；文件密钥在调用时读取，配置序列化保留文件引用。
原生 Codex CLI、真实 embedding 服务、DataFlow、训练框架和推理服务是外部运行依赖。

本工作区的数据盘运行环境在 `.runtime/venv`（Python 3.12）。使用下面的入口会把
安装临时文件、pip/Hugging Face/Torch 缓存也定向到 `.runtime`，无需修改 shell 配置：

```bash
scripts/runtime-python -m loopai.mcp.server --jobs-dir outputs/jobs
scripts/runtime-python scripts/check-runtime.py
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 scripts/runtime-python -m pytest -q
```

本地环境只读复用数据盘上的 Python/Torch 基础库；新增或覆盖的包安装在
`.runtime/venv`。`requirements-runtime.txt` 固定本轮 Text2SQL/SFT 的兼容版本，
安装记录和环境检查结果保存在 `.runtime/logs`，不包含模型密钥。

- 采集环境：`pip install -e '.[acquisition]'`，或使用已有 HF 环境。
- DataFlow：在执行 pipeline 的环境安装 OpenDCAI DataFlow 及所选算子依赖；可使用
  `.[dataflow]`，按实际项目版本选择兼容版本。
- 训练：使用任务明确指定的 LLaMA-Factory / Verl 环境；JSON 到 GRPO Parquet 转换
  额外需要 pyarrow，可安装 `.[grpo-data]`。

## Text2SQL 原始三源蒸馏

原始 BIRD TRAIN、SQaLe-2 和 SpatialSQL 的统一读取、规则筛到 3,000 条、
原生 thinking 答案生成、SQL 提取和标准答案执行等价性筛选，见
[`text2sql_distill` 说明](loopai/skills/ObtainerCLI/text2sql_distill/README.md)。
入口为 `scripts/run-text2sql-distill`，最终输出 `final.jsonl`；不使用下方旧合成试跑的审核门禁。

## Text2SQL 合成试跑

`loopai.skills.ObtainerCLI.text2sql_pipeline` 参考已安装 DataFlow 的官方 Text2SQL
生成与后处理产线，使用数据库种子生成 SQL、问题、独立 CoT 候选、执行投票和语义审查。
`.[text2sql]` 固定该产线已验证的 DataFlow、SQLGlot、pandas 与 tokenizer 版本。
原生问题筛选依赖 `http://127.0.0.1:8000/v1/embeddings` 的 `BAAI/bge-m3` 服务；
该端点是独立运行依赖，启动试跑前应确保可用。
种子包含 `sample_id/db_id/database_path/schema/objective/capability_id/split`，其中
`split=train`。同目录或上层的 `database_manifest.json` 提供隔离数据库路径和
`source_database_path`，用于读取 TRAIN 库的 `database_description/*.csv`；也可在
种子中明确提供 `database_description_path`。不要把评测问题或参考答案作为种子。
可用 `target_difficulty=simple|moderate|challenging` 明确要求生成难度；未指定时使用
默认混合。这是生成目标，不能当作官方 BIRD 难度标签或最终难度的证明。
可用 `query_family=retrieval` 要求保留单条记录的非聚合检索；未指定时允许自然所需的操作。
最终题型分布必须按实际产出核实，不能用输入标签代替。

```bash
scripts/runtime-python -m loopai.skills.ObtainerCLI.text2sql_pipeline.pipeline \
  --input /absolute/path/seeds.jsonl --output-dir /absolute/path/fresh-trial \
  --limit 60 --workers 4
scripts/runtime-python scripts/check-text2sql-trial.py /absolute/path/fresh-trial
```

教师读取 Starter 的 rollout 模型，并发上限 64；临时 HTTP 服务错误最多退避重试六次，
模型内容/格式错误最多生成两次。最终仍失败的服务请求会单独记录，不能报告为完整成功。
答案生成阶段使用 16K 总上下文并保留完整 thinking；
其余阶段使用 8K。SQL 草稿保留完整 DDL，辅助列说明与值样例有独立预算；最终答案
保留完整 DDL 和全部官方列定义，仅按问题/evidence 选择完整的相关类别域，不用参考
SQL 选择上下文。独立步骤只读问题/evidence 提取所需输出字段，并在规范任务中明确，
候选 SQL 必须匹配输出列数。最终 CoT 不接收草稿 SQL。每库完成后持久化结果；`status.json`、`accepted.jsonl`、
`source_snapshot/` 和各库的阶段、请求、拒绝记录用于复核。每次试跑使用新目录。

每题独立生成五份完整答案，按保留重复行和必要排序的执行结果分组；整数与等值
浮点数视为同一数值。同一执行结果中的不同 SQL 写法也分别接受语义审查，并提供实际结果差集与字段统计；只有
一个分支通过、且至少两份完整答案支持该分支时才进入推理审查。该分支中的每份完整
原始 CoT 分别审查，选取完整通过的较短原始答案，绝不拼接或改写推理。长 CoT 按重叠片段
逐段审查，审核请求不超过 8K，总输出始终保留完整原始推理。每段按原文划分为带编号的
连续片段；审核必须覆盖全部编号并核实每个片段的实质断言，程序按编号提取原文，
避免模型复述引文。缺失、重复、虚构编号以及错误或无依据的断言均不能通过。
不能用正确的最终 SQL 掩盖错误推理；与 SQL 语义审查分别执行。
必要时只缩减审核辅助列说明和类别域预算，完整 DDL 与原始推理 token 始终保留。草稿 SQL 只作诊断，
不能覆盖正确的不同结果分支。类别计数会对照真实维表检查遗漏分组；未说清零计数
范围的生成问题会先澄清，再完整经过后续检查。复杂或隐含人群范围仍需语义评审。
简单查询按保留值、条件、重复行和排序语义的 AST 去除别名重复。自动执行一致性、
格式及预算检查均不能代替答案语义评审。
草稿因保留字标识符产生 SQLite 语法错误时，可补引号后重新执行；该修复不改写任何
教师的原始完整答案。其他草稿验证失败可在保留目标难度、能力与信息需求的条件下
修复一次，再执行全部校验和后续流程；仍失败的草稿明确拒绝。较长问题会先按自然
BIRD 风格压缩，再重新检查对应关系。复核脚本要求导出答案能够从对应规范任务的原始 API 回复重建，
并把每个原文片段的审核结论与对应的实际 API 回复核对。
草稿因空结果、超时、无效字段或连接粒度检查失败时，还可经原生 `PromptedGenerator`
修复一次；修复任务保留原能力、难度与信息需求，之后重新执行全部下游检查。
通过同一结果分支的完整原始 CoT 会分别审核，再选最短的完整通过版本；不拼接或
改写推理。组件难度诊断针对最终选中的 SQL 计算。

HTTP 408/429/5xx 等临时服务错误最多尝试六次，并以 2～30 秒退避；生成或格式失败
最多尝试两次，最终答案重试始终使用同一规范任务。请求日志以独立调用 ID 关联
重试，耗尽的服务失败会使试跑状态包含错误，不能当作普通质量过滤或成功完成。

自动验证后，按 `reviewing-dataflow-pipeline` 完成六维独立评审。发布评审通过后，
导出只含三个 SFT 字段的文件；`--preview` 只供评审预览，不表示发布通过。

发现最终 SQL、完整 CoT 错误或正确性未确定时，直接拒收整条原始样本，不逐条修补答案。
`scripts/select-reviewed-text2sql.py` 可将完整的逐条审核决定应用为新候选目录：
决定文件需绑定原始 `accepted.jsonl` 的 `source_sha256`，并为每条记录给出
`sample_id/source_position/output_sha256/decision/reason`；`decision` 为 `keep/reject/uncertain`，
仅保留 `keep`。新候选逐字节保留原始记录，共享原始生成证据，保留拒收去向和来源哈希，
并重新验证、评审其最终 SHA。原始生成结果及既有评分保持可追溯。

```bash
scripts/runtime-python scripts/select-reviewed-text2sql.py \
  /absolute/path/trial /absolute/path/decisions.json /absolute/path/reviewed-trial
scripts/runtime-python scripts/check-text2sql-trial.py /absolute/path/reviewed-trial
```

```bash
scripts/runtime-python scripts/export-text2sql-sft.py \
  /absolute/path/fresh-trial /absolute/path/fresh-trial/sft.jsonl
```

## 内容边界

- `skills/`：外层闭环/数据调度，以及五个 worker 的独立职责。
- `loopai/mcp/`：五类服务，共 29 个工具；统一入口不注册旧别名。
- `loopai/skills/`：持久 Codex 任务、Trainer 执行辅助、单项 BIRD 评测 helper。
- `loopai/agents/Obtainer/datamixer/`：确定性数据湖、真实 embedding、污染保护、
  L4 recipe JSONL 导出、全量 chunk runner，以及 DataFlow 生成/评审参考。
  路径沿用原包名，不含 Obtainer agent 或编排器。

没有迁入 UI/API、LangGraph 编排、旧 Node SDK runner、Configer、Looper、MathLoop、
BirdText2SQLLoop、Search/SFT Export agent、独立 Ingest/Obtainer MCP、旧工具别名、
异构字段映射、运行数据、模型和实际凭据。BIRD helper 仅负责单次评测，不调度闭环。

BIRD helper 的 EX 使用官方 `set(raw SQLite rows)` 口径，忽略重复行和行顺序，
保留列顺序、浮点精度及 bytes 原值；预测与标准 SQL 在同一连接顺序执行，默认
共用 30 秒超时，不再采用旧的浮点舍入、Counter 或结果行数上限。来源固定为
AlibabaResearch/DAMO-ConvAI `dec31ae335d7a5168ee17d5cc40c105e0da66d4e`
的 `bird/llm/src/evaluation.py`。实现用独立子进程超时替代官方 `func_timeout`，
30 秒也包含子进程启动开销；可用 `BIRD_SQL_TIMEOUT_SECONDS` 覆盖，并在 summary
记录实际预算和判分来源。`BIRD_SQL_MAX_ROWS` 只作用于保留的旧 `_execute` helper。
历史实验导入的 `_value` / `_execute` 保持原语义；它们不参与新的 `evaluate()` EX，
历史缓存和导出包也不会被就地修改。Text2SQL 数据筛选算子的严格等价性判断保持原规则。

Trainer 配置由当前 Codex worker 选择，再由确定性 helper 校验/落盘；任务状态使用
文件，不依赖 API 数据库。模板保留用户选择的超参数，不套用旧 BIRD 专属限制。

完整流程见 [外层 skill](skills/loopai-loop/SKILL.md)，数据命令见
[data.md](docs/data.md)，异步与反问合同见 [mcp.md](docs/mcp.md)。

## 验证

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest -q
```

生命周期测试用可控的 CLI 替身验证真实的 detached process、MCP transport、反问续接、
重启、失败与取消；数据测试验证实际临时 warehouse、去污染阈值、L4 导出和 chunk。
它们不等同于已完成真实模型调用或 GPU 训练；部署后仍需在目标服务和环境跑实际任务。
