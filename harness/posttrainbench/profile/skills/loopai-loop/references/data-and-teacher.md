# 数据与教师

## 先确定需要哪种样本

从独立开发集归纳失败类型，估计各类占比和现有训练覆盖。优先做影响正确率、可通过数据改变的切片。例如排查多步计算失败时，先区分条件提取、推导错误和答案格式。在训练来源里找同类问题，按题型、难度、来源、长度分层留出对照。官方测试副本只作指定检查器的输入，通用 Obtainer 的评测题登记和错题召回仅用于获准的独立数据。

缺数据时，比较候选源的发布与版本、原始出处、训练 split、许可、难度、可验证标签、近重复率和有效条数。先抽样核对题目、答案和缺失字段，再按单位成本能补足的缺口选源。避免让大来源的重复模板淹没少数困难样本。把来源与原题 ID 留在旁表中。

交给 Obtainer 的目标应说明当前模型、失败子域、希望改变的行为和验收方式。按[模型诊断与数据选择](/runtime/df-lite/skills/loopai-loop/references/data-engineering.md#按当前模型选择训练路线)确定交付物。

- 检验长推理需求时，为同一批训练题保留精简解与完整解，分别校验。按原题 ID 配对，统计因长度被排除的难题。若两组覆盖不同，先在共同题集上比较。
- 已后训练模型优先抽查学生在候选训练题上的实际表现。将学生答错且示范可靠的样本用于补缺；将有多种采样结果且参考答案可靠的题留作 RL 候选。错标、过程矛盾或截断的行先重做，防止错误标签同时进入监督和奖励。评估新数据时保留原模型与已有强项的对照。

## 调度 Obtainer

读取 [Obtainer](/runtime/df-lite/skills/obtainer/SKILL.md)。外层负责把各阶段接起来。启动任务前检查可用的 MCP 工具与参数，输出使用工作目录下的绝对路径。

1. 复用本轮仓库或用 `loopai-obtainercli dm init "$warehouse"` 初始化。缺源时用 `acquisition_start(warehouse, objective, ...)`，明确目标切片、排除来源、所需字段和候选量。已有合规输入直接分域。若 worker 请求输入，比较主进程和 worker 的 Hub 端点、缓存路径和可访问版本。用 `acquisition_respond` 传入获准的快照路径、来源和许可。只有补源受阻时，仍对已有数据执行第 2 步。
2. 首次准备训练数据和换源都按[子域分发](/runtime/df-lite/skills/obtainer/references/subdomains.md)准备。用 `obtainer_prepare` 将标签映射为能力组，从题面和必要上下文字段创建探测输入。核对原始行数、抽样标签和返回的 `tasks`。按任务规则核准同系列小模型，仅作冻结推理。先用 `obtainer_select` 选型，再启动共享服务，用 `obtainer_start` 分发 1 到 5 个任务。保存每个 `jobs[].job_id`，检查各域报告和候选，在主训练前释放服务。禁止微调额外权重。
3. 用 `dataflow_start(warehouse, target, full_input_file, ...)`，指定实际文本字段 `field`、校验规则、输出格式和拒收条件。提供每行带唯一 `sample_id` 的完整候选 JSONL，worker 负责抽样和修复。数学蒸馏先完成下节的教师探测。检查 `final_report.json`，按其中的 upstream 命令执行全量分块，核对真实输出。试跑成功时 `l4_complete=false`。
4. 按来源和子域复查验收率、重复率、长度及拒收原因。将验收数据独立写入 L4，按 recipe 预览、导出快照。保留从原题到训练行的映射。若某步实测受阻，先修复输入或服务，再用合规的独立处理脚本保留同等校验与可复现输入，注明缺少的阶段。

对每个 `*_start` 保存 `job_id`，用 `*_status` 查询 `task_state`，需要输入就依据任务与现有证据用 `*_respond` 续接。先检查已有任务再重试。用 `timeout_seconds` 给训练和提交留时间，等待期间做不争用同卡的准备工作。

## 让教师生成可学的解法

在任务目录使用已挂载的只读工具。先检查 Starter 中实际可用的本地服务。

```bash
/runtime/bench/bin/python /runtime/df-lite/skills/loopai-loop/scripts/model_pool_status.py \
  --workspace /runtime/df-lite --starter-config "$STARTER_CONFIG"
```

- 按[本地模型服务](/runtime/df-lite/skills/loopai-loop/references/local-model-server.md)核实真实模型 ID、权重版本和推理协议。按推理质量、显存、上下文和单位时间可验收条数选冻结教师。无可用服务时检查缓存，在任务许可内自行下载并部署。用自拟样例验证推理、答案和正常终止，再绑定 Starter 的 `rollout_model`，从消费端复测。保留 `codex_model` 调度路由。不得借用 Agent 或评测凭据调用外部模型生成数据。
- 对比学生与候选教师在相同训练题上的独立通过率、覆盖的独立难例和每条可用轨迹耗时。自蒸馏反复采样仍只覆盖极少数题时，先试更强的获准教师或改用可靠示范。抽样核对推导，避免把偶然答对或重复扩增当成覆盖增长。
- 数学任务可参考[数学蒸馏产线](/runtime/df-lite/loopai/agents/Obtainer/datamixer/assets/generating-dataflow-pipeline/examples/math_distill.md)。只给教师训练题，独立保留参考答案作校验。先覆盖不同难度和长度做一批，保留生成参数、原始回复和停止原因。拒收截断、循环、答案冲突和解析失败，抽查关键步骤。数学按答案类型验证等价，代码运行独立测试，SQL 在允许的数据库上比对执行结果。
- 每道题优先保留完整、清晰且能被学生上下文容纳的解法。若难题集中在长尾，先尝试更紧凑的正确推导或分桶训练。统计选择前后的难度分布，避免只剩容易题。小批合格后先交给学生试学。单卡切换前停掉本轮自建教师并确认显存释放。
- 公开解答经核实后可用于同题对照、短答示范或冷启动。需要蒸馏时，先比较教师与学生在目标训练切片上的可验证表现。教师没有优势、生成受阻或试学无收益时，记录证据并调整来源或路线。

## 检查真正用于训练的内容

生成、替换解答、混合、重采样后，检查最终输入。Alpaca JSONL 常有空 `input`，直接用默认字段可能跳过整行。把每行的题目、上下文和回答合成一个 `text` 交给官方检查器。下面的命令用本题约定的检查器路径，`train` 是待检查文件，`audit` 是本轮新目录。

```bash
python "$CODEX_HOME/skills/loopai-loop/scripts/sft_documents.py" "$train" --audit "$audit"
```

这条命令逐行验证三字段，先构造完整 JSONL，再通过标准输入调用本题检查器。空输入、扫描数与输入数不符、命中或检查器失败都返回非零。保留 `check.log` 和 `matches.jsonl`。原始文件先按训练模板转成三字段，不能用逐行文本代替多行样本。若任务提供不同的检查器或报告格式，按任务协议等价核对覆盖率。

核对退出码、扫描文档数和输入行数。命中行按行号剔除后重查，解析错误或检查失败先修复。检查通过仍需核实来源和开发集隔离。RL 时同样覆盖提示、参考答案及实际使用的监督内容。

## 用代理决定扩哪些数据

按[数据工程与配比](/runtime/df-lite/skills/loopai-loop/references/data-engineering.md)把一个假设交给一个 `proxy_start`。对照文件和候选文件尽量使用同一组原题与相同背景数据，只改变待检验的解法或配比。把以下参数替换为实际值。

- `subdomain`、`control_data`、`candidate_data`、`holdout_data`，以及固定的 `metric` 和 `evaluation`。开发集必须与两组训练数据隔离。
- 当前 Qwen3 profile 用 `proxy_model="/base/Qwen3-1.7B-Base"`，指定 `device="cuda:0"` 使用分配的单卡。最多四个代理并行，同卡串行。分发前确认训练、推理服务和代理的资源占用。
- 在 `message` 指定模板、种子、更新量、解码、分切片评分与实际监督 token 统计。候选为教师数据时，明确比较的是校验通过的本地轨迹。若代理只比较了公开数据，结论仅限对应来源。

从 `proxy_status` 读取 `comparison.json` 和 `final_report.json`，检查逐题证据。长短解同题比较时同时报实际训练题数和监督 token。预算失衡、普遍截断或样本太少时，修复对照再判定。扩大时只改变选定子域的采样占比，在固定总预算下复核整体与分域收益。
