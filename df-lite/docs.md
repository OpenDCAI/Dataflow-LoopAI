
Abstract
领域大语言模型的持续优化需要将评测发现转化为数据与训练决策，但现有方法和工具往往只覆盖其中部分环节，难以支持跨任务、可追踪的迭代流程。本文提出 LoopAI，一个面向领域模型优化的图式工作流系统，将任务评测与错误分析、能力缺口驱动的数据发现和合成、模型训练及复测组织在同一流程中，并支持人工决策、任务恢复和跨轮审计。在数学、代码生成和 Text2SQL 任务上的初步实验表明，基于 LoopAI 合成数据迭代后，Qwen3-8B-Base 在排除评测集合后的数学 Primary 指标、BIRD 和 HumanEval+ 上分别由 37.11、41.26 和 56.10 提升至 41.45、53.28 和 79.27；数学任务进一步进行 GRPO 训练后达到 48.84。实验结果显示，LoopAI 能够支持多任务领域模型的数据迭代优化，不同数据规模、合成轮次与训练阶段的效果则因任务而异。
1、Intro
大语言模型的能力不仅取决于模型规模与训练算法，也取决于训练数据的质量、覆盖范围以及数据与目标任务之间的匹配程度。随着模型进入代码生成、数学推理和行业文本等具体场景，通用能力并不能保证模型稳定满足领域要求。模型部署后的评测能够暴露这些能力缺口，而围绕缺口持续补充和筛选数据、更新模型并重新验证，因而成为领域模型适配与迭代的重要过程。近年来，自训练、合成数据和自反馈等研究进一步探索了利用模型自身生成、执行结果或评价信号改善模型的可能性（[@wang2023selfinstruct; @singh2024restem; @liang2025dataflow]）。

然而，从一次评测结果走到可信的下一轮训练，仍涉及一系列相互依赖的工作：评测需要保留足够的任务证据；诊断需要区分模型缺陷、数据标签错误和评测流程问题；数据策略需要将诊断转成可执行的检索、筛选或构造要求；训练完成后还需要在可比较的条件下复测，并保留每轮决策和产物。现有自改进研究已经提供了多种有效机制，但多数聚焦于特定任务或特定反馈通道。例如，SelfCodeAlign 利用代码执行筛选自生成训练样本，Absolute Zero 以可验证的自生成任务驱动强化学习，SCoRe 训练模型进行多轮自我纠错；LoopTool 则进一步将工具调用能力探测、标签核验、失败样本扩增和 GRPO 训练连接成领域内的迭代闭环（[@wei2025selfcodealign; @zhao2025absolutezero; @kumar2025score; @zhang2026looptool]）。这些工作证明了任务反馈可以用于更新数据或模型，也使研究问题从“能否形成反馈循环”推进到“如何把不同任务、数据来源和训练决策组织成可复现、可审核的持续优化流程”。

在我们的调研范围内，尚未发现一个公开系统同时将多类领域任务的评测与证据分析、面向能力缺口的数据发现和构造、训练后端执行、人工决策、断点恢复以及跨轮审计纳入同一套模型优化流程。现有自改进方法通常围绕特定学习算法、任务或反馈信号展开，例如 SelfCodeAlign 利用代码执行筛选合成样本，Absolute Zero 通过可验证的自生成任务进行强化学习，SCoRe 针对多轮自我纠错进行训练；LoopTool 则面向工具调用任务，将能力探测、标签核验、失败样本扩增和 GRPO 训练连成闭环（[@wei2025selfcodealign; @zhao2025absolutezero; @kumar2025score; @zhang2026looptool]）。与此相应，HELM、OpenCompass、EvalScope 和 Inspect 主要提供模型评测能力，DataFlow 与 NeMo Curator 支持数据处理和构造，LLaMA-Factory 与 veRL 提供微调或强化学习训练后端（[@liang2022helm; @opencompass2023; @evalscope2024; @inspectai2024; @liang2025dataflow; @nemo_curator2024; @zheng2024llamafactory; @verl2024]）；这些代表性工作分别覆盖了优化流程中的重要环节，但跨阶段衔接及其状态管理仍需要使用者结合具体任务完成。即使系统能够运行多个节点，若缺少样本来源、评测口径、诊断依据、训练配置和复测结果之间的对应关系，就难以追溯模型变化与具体数据或决策的联系，也难以可靠地恢复中断任务；评测透明度研究及关于数据污染对评测可靠性影响的研究进一步说明了保留评测条件和数据关系的重要性（[@liang2022helm; @cheng2025surveydatacontaminationlarge; @xu2024contamination]）。因此，这里的缺口并非缺少已有闭环工作，而是缺少一个面向多任务领域适配、将自动化执行与人工审核、状态恢复和审计记录共同纳入设计的工作流系统。
基于上述问题，我们希望构建一种面向领域大语言模型迭代优化的工作流系统，将优化过程组织为“评测—分析—数据获取与构造—训练—复测”的连续流程。系统应能依据任务类型运行代码、Text2SQL、数学或通用文本评测，保留相应证据并据此诊断失败模式、形成能力与数据需求；再根据这些需求检索、清洗、筛选或构造训练数据，并将训练任务交由配置的后端执行。任务配置、数据处理和阶段结果等关键环节应允许人工补充信息或调整决策；任务状态与产物应按版本关联，并通过 checkpoint、事件和结果记录支持中断恢复与后续复核。这样的设计旨在使评测、数据、训练及复测环节在同一任务上下文中衔接和追踪，同时不将底层评测器、数据算子或训练算法本身视为系统贡献。

基于这一设计目标，我们提出 LoopAI，一个面向领域大语言模型迭代优化的图式工作流系统。LoopAI 包含 Judger、Analyzer、Obtainer 和 Trainer 四个功能节点，以及负责意图识别和任务编排的 Starter、负责长任务上下文整理与续接的 Looper。Obtainer 提供数据集获取和网页数据获取能力，并通过 WebCrawler 和 Constructor 插件分别接入网页采集与数据处理。各节点协同完成任务评测、错误诊断、数据准备、模型训练及后续复测，并保留人工决策与任务恢复入口。与 SelfCodeAlign、Absolute Zero、SCoRe 等方法相比，LoopAI 的侧重点是跨阶段工作流与任务生命周期管理；与 LoopTool 相比，LoopAI 关注代码、Text2SQL、数学及通用文本等多类任务的流程组织，而 LoopTool 提供了面向工具调用任务的模型感知数据训练算法和实验验证。上述差异是系统范围和设计目标上的差异，并不意味着 LoopAI 在学习算法或模型收益上优于这些方法；这需要通过受控实验验证。

我们在数学、代码生成和 Text2SQL 任务上评估 LoopAI，并考察不同合成数据规模与迭代轮次下的模型表现。以 Qwen3-8B-Base 为起点，初步结果显示，LoopAI 数据迭代后模型在三类任务的代表性基准上均取得提升：排除评测集合后的数学 Primary 指标由 37.11 提升至 41.45，BIRD 指标由 41.26 提升至 53.28，HumanEval+ 由 56.10 提升至 79.27；继续进行 GRPO 训练后，数学 Primary 指标达到 48.84。结果表明，基于评测错误的定向数据合成有助于领域模型优化，而数据规模与迭代轮次的影响因任务而异。

本文的贡献总结如下：

1. **提出面向领域模型优化的多任务工作流系统。**将评测、数据和训练组织为可编排、可追踪的闭环流程，并支持人工决策、任务恢复与跨轮审计。
2. **构建由评测错误驱动的数据迭代机制。**围绕能力缺口召回并合成训练数据，支持多任务适配及不同数据规模和迭代轮次的优化。
3. **在数学、代码生成和 Text2SQL 上开展实验。**初步结果显示，LoopAI 数据迭代提升了 Qwen3-8B-Base 在三类任务代表性基准上的表现，并呈现了不同数据量、迭代轮次和训练阶段的效果差异。
2、Related Work
2.1 基于自生成数据的自训练
自训练方法从模型生成的答案、推理过程或偏好中构造监督信号，再通过微调或偏好优化更新模型。STaR 根据答案正确性筛选推理过程并迭代训练，Self-Instruct 通过生成和过滤指令扩展监督数据；Large Language Models Can Self-Improve 则利用无标签问题生成高置信度推理答案，在没有人工答案标注的条件下进行自训练。ReSTEM 进一步以可验证奖励筛选模型生成的轨迹，并交替执行采样和微调（[@zelikman2022star; @wang2023selfinstruct; @huang2023selfimprove; @singh2024restem]）。代码领域的 SelfCodeAlign 从种子代码提取概念、生成任务和候选程序，再以测试执行结果筛选训练样本（[@wei2025selfcodealign]）。相关综述将这些工作归入不同的自进化路线，说明“自训练”涵盖了从合成监督到反馈驱动参数更新的多种机制（[@wang2024selfevolution; @tao2024selfevolution]）。与这些方法以样本生成、筛选或单一训练机制为主要研究对象不同，LoopAI 关注如何从领域评测中发现缺口，并将数据获取、构造、训练和复测组织为可追踪的任务流程。
2.2 自反馈、自奖励与 self-play
自反馈研究涉及不同的改进对象和反馈来源。Self-Refine 根据自然语言反馈迭代修改当前输出，CRITIC 则借助外部工具核验并修订答案；Reflexion 将环境反馈总结为文本记忆，供后续 Agent 任务检索使用（[@madaan2023selfrefine; @gou2023critic; @shinn2023reflexion]）。在参数更新层面，RLAIF 使用 AI 反馈构造偏好信号，SPIN 通过当前模型与先前模型生成的数据开展 self-play，Self-Rewarding 和 Meta-Rewarding 则探索模型自评或元评价驱动的迭代偏好训练（[@lee2024rlaif; @chen2024spin; @yuan2024selfrewarding; @wu2024metarewarding]）。SCoRe 进一步以在线多轮纠错轨迹和强化学习训练模型的测试时自纠错能力（[@kumar2025score]）。与此同时，关于“LLM 尚不能稳定自我纠错”的研究指出，在缺少外部反馈时，推理任务中的自我修订可能无效甚至降低表现（[@huang2023cannotselfcorrect]）；因此，提示模型反思、利用工具或环境反馈、以及通过训练更新模型参数应加以区分。LoopAI 的关注点是接收目标模型的任务评测证据，并据此组织数据和训练流程，而不是提出新的自反馈目标或自我纠错算法。
2.3 验证器驱动与模型感知的自改进
当代码执行、SQL 执行或数学答案验证等规则性评测可用时，验证器能够为样本筛选或策略学习提供可检查的反馈。CodeRL 将程序功能正确性用于代码生成强化学习；Absolute Zero 让模型提出并解决可由代码执行器验证的任务，再以强化学习共同推动任务课程与模型推理能力演进（[@paranjape2022coderl; @zhao2025absolutezero]）。SelfCodeAlign 将代码概念扩展为新任务和候选程序，并以单元测试筛选 SFT 样本；LoopTool 则面向工具调用任务，将能力探测、参考标签核验、错误驱动的数据扩增和 GRPO 训练组成重复闭环，是与 LoopAI 最接近的模型感知数据迭代工作之一（[@wei2025selfcodealign; @zhang2026looptool]）。EvolveR 从 Agent 在线交互轨迹中提炼可复用原则，并通过检索及策略演化促进经验迁移，代表了以经验和策略为中心的持续改进路线（[@wu2026evolver]）。这些方法已经表明，验证器或交互反馈可以进入数据构造和模型更新；LoopAI 的研究范围侧重于跨代码、数学和 Text2SQL 等任务的评测路由，以及评测证据、数据操作、训练任务和后续复测之间的工作流衔接。
这些工作要求 LoopAI 对新颖性作出谨慎界定。LoopAI 不主张首次将失败反馈用于数据和训练，也不提出优于上述方法的强化学习算法。本文聚焦于不同任务验证器、诊断证据、数据处理阶段、人工审核、训练后端和版本复测之间的系统级衔接，并通过多任务案例评估该工作流的覆盖与可靠性。LoopTool 在工具调用任务上对模型感知数据演化做了更具体的算法设计；Absolute Zero 在 verifier 驱动的 self-play 学习上更深入。二者与 LoopAI 的比较应围绕任务范围、反馈机制、参数更新方式、数据谱系、人工控制和实验目标展开。
2.4 评测、数据准备与训练基础设施
评测基础设施为模型适配、任务运行和指标计算提供通用接口。lm-evaluation-harness、HELM、OpenCompass、Inspect、EvalScope 和 OpenAI Evals 分别支持不同范围的语言模型或 Agent 评测；EvalPlus 与 LiveCodeBench 强化代码生成的测试覆盖和时效性，Spider 等数据集及数学基准则构成 Text2SQL 与数学评测的重要基础（[@gao2024lmeval; @liang2022helm; @opencompass2023; @inspectai2024; @evalscope2024; @openai_evals2023; @liu2023evalplus; @jain2024livecodebench; @yu2018spider; @hendrycks2021math]）。数据系统方面，Data-Juicer 支持数据配方探索、处理和数据混合效果评估，DataFlow 提供由可复用算子和领域流水线构成的数据准备框架及自然语言驱动的流水线构建能力；NeMo Curator 则提供大规模数据处理与筛选工具（[@chen2023datajuicer; @liang2025dataflow; @nemo_curator2024]）。训练层面的 LLaMA-Factory、veRL 和 TRL 支持 SFT、偏好优化或强化学习等训练任务；LangGraph 等工作流框架提供图式编排与状态管理原语（[@zheng2024llamafactory; @verl2024; @huggingface_trl2024; @langgraph2024]）。这些工具分别覆盖评测、数据和训练环节。LoopAI 与它们的关系是系统集成和流程组织：将目标模型的评测结论转化为有来源记录的数据操作和训练任务，再把训练产物送回相应评测流程；与 DataFlow 等数据准备系统相比，本文关注的数据流程由模型评测所揭示的能力缺口触发，并与人工决策、任务状态和跨轮复测关联。

3、LoopAI
在下述每个Node (也就是Sub-Agent)板块撰写相应的Pipeline和算法实现
Judger
总体框架
给定一组评测基准 B = {B_pri, B_ext}，包含主任务基准和附加任务基准，Judger 对模型 M 在每一个基准上独立评测。每个基准 B_i 由任务类型 tau_i ∈ {code, text2sql, general_text}、问题集 P_i 以及任务相关的参数共同刻画。调度器（runner）遍历 B，将每个基准的配置注入共享状态，随后执行对应任务类型的评测流程，并将结果聚合为结构化输出供下游分析使用。
基准配置与校验
每个基准条目 b ∈ B 以 JSON 对象形式描述：b = <name, tau, problem_path, case_num, batch_size, ...>。
评测前先进行校验，依次检查：(i) 任务类型合法性；(ii) 问题文件是否存在；(iii) 任务相关必填字段（如 general_text 的 eval_type、text2sql 的 text2sql_dir）；(iv) 通过 check_jsonl_fields 校验 JSONL 数据模式是否符合。配置非法时抛出 CONFIG_ERROR 并终止主任务循环；附加任务的失败则记录后跳过。
Code-gen 评测
对于 tau = code，评测遵循“生成—执行—打分”的范式，执行与打分都在容器里进行：宿主机只负责起 vLLM 与采样，代码抽取、用例执行与判分整段交给评测镜像。按判分后端 `format_type` 分两条支线，使用的评测器不同：
evalplus 后端：使用 evalplus 评测器，包含官方抽取工具与官方评测入口，
 以及构建期预置的 HumanEval+ / MBPP+ 数据集（题数固定）。宿主机只给样本，先做官方抽取、再执行官方案例评测。
LiveCodeBench 后端：使用仓库 fork 的 LiveCodeBench 镜像。该镜像自带生成与判分，容器通过回调宿主机 vLLM 生成，再用自带用例判分，因此宿主流水线没有生成步骤。
样本生成
读取问题集 P，对每个问题按 `case_num` 生成 n个样本，本地部署的 vLLM 服务按 `batch_size` 分批次进行。每个样本记录一条原始补全结果，不截断、不抽取；同一题的多条样本以题目标识加序号区分evalplus 支线由宿主机生成并写出样本文件；LiveCodeBench 支线的生成在容器内完成，宿主机不产出样本文件 —— 容器按「模型标识 / 场景 / 采样数 / 温度」组织原生结果，随后由宿主转写成统一契约（题目标识 + 原始补全 + 抽取结果）。
执行
整段在评测镜像内完成，容器离线运行，题目与样本按只读挂载。evalplus 后端对基础（base）与增强（plus）两套用例分别执行；LiveCodeBench 后端按场景执行，覆盖代码生成、修复、测试输出预测、代码执行四类，其中“修复”场景复用同目录下上一轮“代码生成”的产物，因此需先跑一遍代码生成作为输入（两次运行共用挂载目录）。同一题若有多条待判样本（多测试或多输入），由判分侧按额外标识进一步区分，避免同一题的不同样本互相覆盖。
打分
采用无偏 pass@k 估计器（Chen et al., 2021）：pass@k = E[1 - C(n-c,k)/C(n,k)]，在 k ∈ {1, 10, 100}（满足 n ≥ k）处求值，实现取右侧数值稳定的乘积形式。evalplus 支线在 base 与 plus 两套用例上分别估计，总体指标取 plus 口径（基础与增强用例同时通过才算通过）。LiveCodeBench 各场景还需把上游的百分数 / 比例两种尺度归一为统一口径。结果与 pass@k 值写入对应的基准输出文件（逐样本明细 + 汇总），分数为百分数。失败样本计入总体统计；空失败列表不代表通过。判分前会删除上一轮的结果与汇总文件，避免容器失败时把旧分数当成本次结果。
Text2SQL 评测
对于 tau = text2sql，评测遵循"生成—执行—打分"的范式。
样本生成
读取问题集 P，对每个问题按 case_num 生成 n 个样本，通过本地启动的vllm服务，按 batch_size 分批次进行。每个样本记录一条补全结果 c_j。
执行
线程池对每条补全结果在严格超时（T_max = 3s）内执行隐藏测试用例。对于 code，check_correctness 运行程序并比对输出；对于 text2sql，compare_sql_wrapper 在 SQLite 数据库上执行 SQL 并比对结果。每个问题得到正确数 c ≤ n。

打分
采用无偏 pass@k 估计器（Chen et al., 2021）：pass@k = E[1 - C(n-c,k)/C(n,k)]，在 k ∈ {1, 10, 100}（满足 n ≥ k）处求值。结果与 pass@k 值写入对应的基准输出文件。
通用文本评测
对于 tau = general_text，评测委托给子进程，调用 One-Eval 库进行评测。父进程异步轮询结果队列并发出进度事件。子进程依次执行：
(i) LLM 服务初始化（本地 vLLM 或远程 API）；
(ii) 在缓存数据集上生成答案；
(iii) 依据 eval_type 进行指标打分（如精确匹配、数学验证）；
(iv) 聚合得到统计量 sigma = {accuracy, total_samples, valid_samples}。评测后执行输出健康检查，抽样检查评分记录以检测静默生成失败。
Math评测
对于 tau = math，生成、答案解析与判分都在评测容器内完成，容器通过回调
宿主机 vLLM 生成；启动容器前会校验对外模型名与配置一致，避免请求打到不存在的模型上。问题集支持 JSON / JSONL / Parquet，题干与答案按字段别名识别。
样本生成
按 case_num生成 n 个样本。本任务是唯一把高阶采样项（top-k / min-p /
presence-penalty）真正转发到生成侧的分支；采样参数须满足基本范围（样本数与最大生成长度为正、温度非负、top-p 落在 (0, 1]）。
判分
对每份作答抽取最终答案（`\boxed{}` 形式），与参考答案比对，判定基于数学验证而非字符串比对，以容忍等价写法。
打分
以每题样本数 n 计，输出 pass@n、average@n、majority_vote@n 与格式合规率，均为百分数。容器跑完但无结果文件时直接报错、不产出分数；格式合规率单独记录，用于区分“答案正确但格式不合规”与“答案错误”。
Analyzer
总体框架
给定共享状态中的任务类型、Judger 评测结果、benchmark 信息和 Analyzer 配置，Analyzer 执行“输入检查—评测证据整理—失败样本判因—能力分桶—报告与训练计划生成”的流水线，将评测结果转化为下一轮可执行的数据获取、构造与训练建议。
按照业务处理与交付方式，Analyzer 分为两类：Code、Text2SQL 和 Math 采用评测结果诊断与统一报告交付逻辑；General Text 采用通用指标分析与报告逻辑。前三类任务均围绕 Judger 已完成的评测展开，但分别使用代码执行、SQL 查询和数学作答证据，不共用同一套判因规则。
Analyzer 对外能力位于 loopai/skills/Analyzer，负责运行时配置、任务版本、checkpoint、断点恢复、事件输出和状态写回。具体分析节点负责领域证据处理与报告生成，不重新生成被测模型回答。
输入检查与路由
Analyzer 首先检查任务类型、评测结果来源、输出目录和所需模型配置。评测输入可以来自 Judger 的 bench_result、extra_bench_result 或结果路径，也可以由 analyzer.eval_result_path 等字段显式指定。同一任务类型支持多个 Bench，每个 Bench 保留独立统计和交付目录。
Code、Text2SQL 和 Math 的共同输入是已完成的评测记录，但具体文件结构不同：Code 支持按 Bench 组织的 EvalPlus 结果；Text2SQL 使用查询及其评测结果；Math 支持平铺结果及包含多次作答的嵌套 Rollout 结果。系统先适配来源结构，再组织领域诊断证据，不要求 Judger 三类结果使用完全相同的字段。
内部执行时，Code / Text2SQL 进入 eval_model → analyze_result → draw_conclusion → finish；Math 进入 metric_recommend → metric_score → math_llmaj_label → analyze_metric_report → finish。这里的节点复用属于实现方式，不改变 Math 与 Code / Text2SQL 统一的报告交付定位。General Text 使用指标分析链，并跳过数学判因。
Code / Text2SQL / Math 评测分析
评测结果读取与核验
本阶段遵循“结果读取—评分口径核验—证据整理”的范式。系统保留全部成功与失败记录，以 Judger 的评分作为评测依据，再分析失败原因。总样本数、通过数、失败数和错误分布均使用全量记录统计，不因报告中的题例抽样而改变分母。
新版 Code 以 <bench>_result.jsonl 为主输入，结合相邻 summary 和配套文件核验。base 口径只要求基础测试通过；plus 口径要求基础与增强测试同时通过。报告分别展示基础通过、增强通过和基础通过但增强失败，并独立保留 Judger 官方 pass@k，不用逐次作答通过率替代官方指标。Bench 名称由配置、summary 或文件名解析，不限定为 HumanEval 和 MBPP。
Code 判因以实际送测代码为准，并审计原始回答、自行提取代码与送测代码的差异。已确认的函数提取丢失等预处理问题单独报告，失败仍计入总体统计，但不直接分配模型训练预算。失败测试输入不被当作期望答案，空失败列表也不代表通过。
Text2SQL 整理问题、Schema、生成 SQL、执行结果和失败上下文，区分语法错误、Schema 映射错误及可执行但结果错误等情况。Math Rollout 输入包含 eval[].results[].generations[] 时，直接复用每次作答的 correct 布尔值；普通平铺 Math 输入保留对应的指标适配流程。缺失的题干、参考答案、异常栈或期望输出不由模型自行补造。
失败样本判因
系统仅对失败样本进行判因，同时保留成功样本用于总体统计和能力对照。每条失败样本生成结构化诊断、样本级总错因和一句话短评，供后续错误画像、数据需求和报告生成使用。
Code 根据实际代码、编译与运行状态、断言及可用日志，分析输出契约、语法完整性、接口与作用域、语义逻辑、边界条件和运行效率。Text2SQL 根据查询结构、Schema 与执行证据，分析输出契约、SQL 语法、Schema Linking、查询语义、类型与值及执行效率。Code / Text2SQL 默认按 20 条失败样本分批处理，在已有判因请求中同时生成短评，不额外增加一轮逐条请求。
Math 根据题目、参考答案和模型作答，定位第一个可验证错误步骤，并生成一句话短评与总错因。每个标签都有描述，用于引导模型区分计算、化简、题意理解、公式使用、答案与过程不符、步骤不完整、输出格式及评测异常等情况，而不是仅根据最终答案错误猜测原因。
步骤位置与总错因分别记录：有原文证据且能够定位的样本用于步骤级修复；有可信总错因但无法定位步骤的样本用于整题对比数据，不伪造错误位置。疑似评测异常进入指标审计。Math 重试后仍无法形成具体判因时，保留同版本断点并停止发布完整报告，避免将未完成诊断包装成最终结论。
能力分桶与训练比例
分桶采用“能力主桶—桶内题型或内容领域”的两级结构。Code 和 Text2SQL 使用各自的执行能力桶；Math 使用答案格式、基础计算、代数变换、数学建模、策略与定理、多步推理、验证完整性等能力桶。题型、学科和知识点用于桶内选材，不直接等同于能力缺陷。
系统不将错误占比直接作为训练数据占比，而是计算 w_i = e_i^α × c_i × s_i × v_i × l_i / d_i。其中，e_i 为错误占比，c_i 为归因可信度，s_i 为严重程度，v_i 为迁移价值，l_i 为可学习性先验，d_i 为数据成本。归一化后施加可行的比例上下限；默认 α 为 1，通常采用 5% 下限和 50% 上限，并根据有效桶数量调整。
缺乏可靠证据的 other 类别不直接参与训练预算，评测异常和已确认的预处理问题也不占模型训练预算。当前置问题遮蔽后续能力时，为可能被遮蔽的能力保留少量探索预算。可学习性目前属于工程先验，后续应通过小规模试训测量单位新增数据带来的指标增量，再更新比例。
摘要与中间报告
系统汇总全量评测结果、失败阶段、错因标签、能力分桶和代表性证据，生成规则统计与模型分析。Code / Text2SQL 由 analyze_result 生成中间报告；Math 在 analyze_metric_report 中组织数学审计与错误画像。两者均区分可核验统计和模型解释，避免模型返回不完整时丢失基础信息。
普通 Math 错误画像默认每个标签读取 5 条短评，可通过 critique_samples_per_tag 调整，设置为 full 时读取全部。该参数只控制模型归纳时读取的短评数量，不改变全量分桶计数。Rollout 五档分析读取各档全部已有失败短评。多 Bench 输入保留独立统计，避免总体平均值掩盖局部问题。
Rollout 五档能力分析
Code、Text2SQL 与 Math Rollout 按同题同轮正确比例划分五档：好为全部正确；较好为 75% 至不足 100%；中等为 50% 至不足 75%；较差为大于 0 至不足 50%；差为全部错误。每题作答 12 次时，对应 12、9 至 11、6 至 8、1 至 5 和 0 次正确。
报告结合题型标签与失败短评，分析各档集中在哪些题型、模型出现哪些问题以及应补充什么训练数据。每题仅一次作答时，只有好与差两档有样本，不据此推断多次采样稳定性；缺少题干时只输出有证据的能力需求，不把错因伪装成题型。
结论与训练阶段评估
系统综合数据背景、评测统计、错误画像、能力预算和 Rollout 分档，生成模型改进及数据爬取与构造建议。Code 在证据可用时展示代码行数和控制结构统计，Text2SQL 展示 SQL 长度及查询结构统计，Math 展示学科、题型、知识点和解题过程相关分析。
SFT 转段结论采用是/否二分判断，并说明通过率、格式合规、截断、全错题组和证据完整性等理由。RL 小规模试验适用性独立判断，并结合对错混合题组筛选候选数据。阈值可配置，结论仅代表当前评测范围内是否满足工程条件，不认证训练历史，也不自动启动训练。
训练计划包含 sft_completed、is_sft、is_rl，以及领域 tag、题型标签、训练阶段、题号溯源和数据要求。sft_completed 表示是否满足本次评测范围内的 SFT 转段条件；is_sft 表示是否建议继续 SFT 补强；is_rl 表示是否建议准备 RL 候选数据开展小试。
General Text 指标分析
指标推荐
General Text 遵循“benchmark 识别—指标推荐—指标计算—能力分析—指标报告”的范式，不执行数学步骤判因。metric_recommend 根据 benchmark 名称和 bench_dataflow_eval_type 查询指标 registry，将方案统一为包含 name、priority 和可选 args 的结构。
未命中 registry 时，系统根据评测类型使用回退方案：问答可使用 exact match、token F1 和 extraction rate；选择题使用 choice accuracy；文本生成或评分任务可使用 ROUGE-L、BLEU 和 chrF。通用问答字段结构仅决定相应回退方案，不代表已经选择数学等价性指标。
指标计算
metric_score 根据指标方案与评测明细调用 MetricRunner，结果写入版本化目录，并回写 analyzer.metric_eval_result_path、analyzer.metric_eval_results 和 eval_results，供后续指标报告读取。
指标报告
analyze_metric_report 汇总 benchmark、任务领域、样本数、通过数、主指标与各指标分数，并根据 evaluator 标签、评分理由和可验证规则形成错误画像。主要能力包括指令遵循、相关性、事实性、推理一致性、完整性、语言质量及安全边界；写作、摘要、知识问答等任务领域单独统计，不直接作为能力缺陷。
单纯 exact-match 失败不足以证明事实性或推理错误。证据不足的样本进入诊断队列，不直接占用训练预算。有效能力桶采用可信度、严重程度、迁移价值、可学习性和成本加权，形成数据建议。
该路径生成 metric summary、自然语言评测报告、数据构造与训练建议及 Obtainer 细粒度报告，之后进入 finish。General Text 保持自身报告产物，不与 Code / Text2SQL / Math Rollout 的七份报告交付混为一谈。
历史评测对比
Code、Text2SQL 和 Math 在同一 task_id 下查找同任务类型、同 Bench 的已完成版本。第二轮自动对比最近一轮，第三轮起同时保留与首轮的累计对比；同版本断点续跑不计为新一轮。也可使用 baseline_result_path 或按 Bench 配置 baseline_result_paths 手动指定基准。
样本依据稳定题号、题干、参考答案及适用的数据库或测试身份匹配，不按行号强行对应。多次 Rollout 先汇总每题正确比例，再比较共同题目的等权变化，并统计改善、退步和持平。指标、采样配置、题集及 Code 的 base/plus 口径、测试集哈希和评测器标识均纳入审计；口径不一致或证据不足时，不宣称分数变化代表模型提升。
对比写入完整分析报告、最终报告和训练计划 JSON。General Text 暂不纳入该自动跨轮对比扩展。
状态、Checkpoint 与断点恢复
输出与 checkpoint 按任务版本隔离，目录为 <output_dir>/<task_id>/analyzer/<version_id>/。节点开始前记录 current，成功后记录 last_completed，同时保存节点进度、已完成 batch 和报告阶段缓存。
未明确要求新版本时，标准入口优先检查同一任务的未完成版本并继续；显式指定版本时校验对应 checkpoint。恢复跳过已完成节点、已提交 batch 和有效阶段缓存，from_node 可用于人工指定起点。尚未返回的外部模型请求不能从 token 中间恢复，只能重新发起该请求。
完整 AnalyzerAgent 使用外部 LangGraph checkpointer；standalone 和 Skill runner 使用版本化 SQLite checkpoint，两条内部流水线均支持恢复。旧恢复 checkpoint 可清理，但历史报告与索引应保留，用于跨轮追溯。
模型请求与超时处理
报告模型请求默认超时为 300 秒，可通过运行配置调整。发生 timeout 或 524 等超时后，系统记录耗时与输入长度，压缩上下文重试一次。超时不一概归因于数据集过大，还需区分模型响应、网络和代理网关限制。报告按阶段保存，已完成内容可以复用，失败阶段不登记为成功。
实时事件与结束汇总
Analyzer 使用公共 get_event_writer 和 StreamEvent，记录初始化、节点开始、batch 完成、模型等待心跳、节点完成及失败。事件写入当前版本的 analyzer.pkl，供 WebUI 或 stdout 消费。整体进度结合节点权重、已完成工作与等待阶段估计，不代表精确的剩余耗时。结束时返回统一成功或失败响应，并回写任务、版本、报告路径和历史对比结果。
输出与下游衔接
统一报告交付
Code、Text2SQL 与 Math Rollout 按 Bench 或数据集独立交付七份文本报告、训练计划 JSON 和增强 OJ：
文件	内容
01_数据集背景与评测概览.txt	数据背景、来源、字段及全量评测概览
02_完整分析与审计报告.txt	错误画像、证据审计、分桶依据及历史对比
03_最终报告.txt	总体结论、改进方向及训练阶段判断
04_模型改进建议.txt	待补强能力、优先级及验证方法
05_数据爬取与构造建议.txt	数据来源、样本结构、能力预算及验收要求
06_Rollout五档能力分析.txt	各档题型、失败模式及训练数据需求
07_SFT与RL训练阶段评估.txt	SFT 二分结论、RL 小试建议及理由
08_training_plan.json	领域 tag、SFT/RL 用途、布尔决策及溯源
09_oj_enriched.jsonl / .json	原评测记录的错因与短评增强副本
文本采用 UTF-8 BOM 与 CRLF 换行，正文保持人类可读，不附加大段原始 JSON。增强 OJ 保留全部成功与失败记录、原始顺序和字段值，仅为失败记录增加 overall_error_tag 与 short_critique。Math 嵌套输入保留原 JSON 层级，将字段加到具体失败作答，不覆盖输入文件。旧的非 Rollout Math 输入仍保留五份文本加增强 OJ的兼容输出。
下游读取与数据构造
统一交付路径通过 state["analyzer"]["report_artifacts"][Bench]["files"] 提供。内部摘要、模型缓存和 checkpoint 留在版本运行目录，不混入交付报告包。
Obtainer、Constructor 和 Trainer 可读取能力预算、领域标签及数据要求，构造独立同类训练数据。题号仅用于证据追溯，不直接回收 benchmark 题目与答案作为训练数据。General Text 则通过自身的指标报告和数据建议路径衔接后续流程。


Obtainer
1. 功能定位与系统边界
Obtainer 面向训练数据生产，接收 Analyzer 输出的数据缺口、Judger 评测失败证据、训练计划和用户数据需求，生成可查询、可验证、可复现、可导出的训练数据资产。生产实现由 ObtainerCLI、DataMixer、dataset-acquisition-agent、DataFlowAgent、recipe 和 SFT export 组成。
Obtainer 的输入可抽象为需求对象：
[
R={\mathcal{C},\mathcal{T},\mathcal{D},\mathcal{Q},\mathcal{S},\mathcal{E}},
]
其中：
●(\mathcal{C})：目标能力集合，例如代码修复、Text2SQL、数学推理或通用问答；
●(\mathcal{T})：训练记录契约，包括 user、assistant、context、answer 和 metadata 字段；
●(\mathcal{D})：领域、语言、stage、来源和数据规模要求；
●(\mathcal{Q})：质量条件，包括正确性、格式、去重、去污染和安全要求；
●(\mathcal{S})：数据来源约束，例如 Hugging Face 数据集、网页语料或已有湖内数据；
●(\mathcal{E})：导出条件，包括目标质量等级、recipe、采样比例和文件格式。
需求解析器将自然语言需求转换为可执行意图：
[
R\rightarrow I=(o,K,N,\tau,q,\ell,\pi),
]
其中 (o) 是 objective，(K) 是检索关键词，(N) 是目标数据规模或数据集数量，(\tau) 是任务类型，(q) 是质量门控，(\ell) 是目标质量等级，(\pi) 是 domain、stage、来源和能力桶的配比计划。
完整执行链路为：
[
I\rightarrow B\rightarrow A\rightarrow G\rightarrow F\rightarrow X\rightarrow E,
]
其中 (B) 表示 lake bootstrap，(A) 表示 acquisition，(G) 表示湖级数据门控，(F) 表示 DataFlow pipeline 生成与评审，(X) 表示全量执行和写回，(E) 表示 recipe 导出。主协调器保存阶段状态和门控结果；受管 worker 执行外部数据发现与下载；DataMixer 管理样本、索引、查询、lineage 和导出；DataFlowAgent 管理后处理 pipeline。
Obtainer 输出包括：
1.可复用的 DataMixer warehouse 和 lake pointer；
2.数据集登记、标准化 JSONL、下载报告、入湖报告和索引报告；
3.DataFlow pipeline、trial 输入/输出、算子计数和 rubric 评审报告；
4.全量处理后的 L4 数据、recipe、manifest、snapshot 和 lineage；
5.final_report.json 以及面向 UI 的状态事件。
模型训练、模型基准评测和训练 checkpoint 选择由 Trainer、Judger 和 Analyzer 负责。Obtainer 对训练数据的来源、结构、质量和交付完整性负责。
2. 数据湖架构
2.1 数据湖的功能
DataMixer lake 为所有数据阶段提供统一存储和统一查询接口。其功能分为四层：
功能层	主要职责	典型对象
内容层	保存不可变样本内容，按内容哈希去重	CAS blob、原始 payload、处理后内容
目录层	保存数据集、样本和可过滤 metadata	dataset、sample、domain、stage、quality_level
索引层	提供全文和向量检索	keyword index、vector index、embedding metadata
运营层	保存操作、状态、快照和导出审计	audit、run、manifest、snapshot、lineage
数据湖的作用可以表示为：
[
\operatorname{Lake}(D)=\operatorname{Store}(D)+\operatorname{Catalog}(D)+
\operatorname{Index}(D)+\operatorname{Lineage}(D).
]
所有样本通过 sample_id 关联内容和 metadata，通过 dataset_id 关联来源数据集，通过 lineage 关联产生该样本的处理操作，通过 snapshot 关联某次稳定导出状态。该关联关系支持来源追溯、重复检测、污染检查、分桶采样、跨轮比较和导出复现。
2.2 项目指针与 warehouse
.datamixer/lake.yaml 是项目级 lake pointer。它记录当前 warehouse 路径、backend、namespace 和无凭据的 Obtainer runtime context。runtime context 可以包含默认 webagent、模型名称、最近 acquisition run、campaign id 和 task id。凭据不写入 pointer。
DataMixer warehouse 的标准目录为：
<warehouse>/ ├── datamixer.toml       # warehouse 标记、版本和存储 codec ├── catalog.db           # SQLite catalog ├── blobs/                # 内容寻址存储（CAS） ├── index/                # L3 向量索引和全文索引 ├── exports/              # recipe/export 物化结果 ├── obtainercli_audit/    # 操作和监控审计 JSONL └── runs/                 # 按配置保存的处理运行目录 catalog.db 保存 dataset registry、sample metadata、核心字段、质量等级、来源、token 统计和 lineage 引用。blobs/ 保存内容主体，内容哈希作为稳定地址。index/ 保存向量和全文索引，索引构建依赖已经入湖的数据。exports/ 保存导出文件及其 manifest、digest 和 snapshot 关联。worker、DataFlowAgent 和 orchestrator 的详细运行目录通常位于 outputs/obtainer/ 或调用方指定的 run 目录中。
单条 lake record 可表示为：
[
s_i=(id_i,d_i,x_i,m_i,p_i),
]
其中 (id_i) 为 sample_id，(d_i) 为 dataset_id，(x_i) 为 CAS 内容，(m_i) 为 catalog metadata，(p_i) 为来源和处理 lineage。核心 metadata 包括 quality_level、stage、domain、task_type、source、source_uri、license、n_tokens、tokenizer、is_contaminated 和 dedup_cluster_id。未提升为核心列的扩展字段保存在 per-sample tags 中。
2.3 DataMixer 内部层与样本质量等级
代码注释中还存在 DataMixer 内部层次命名：L1 content store、L2 catalog、L3 index、L4 operator layer。该层次描述存储和计算组件。样本 quality_level 描述数据处理状态。两套命名使用相同的编号，但含义独立。
样本入湖时必须显式提供 quality_level，合法值为 L1、L2、L3、L4。DataMixer 不依据 stage、processing_level、quality_score 或字段名推断质量等级；批次参数和记录字段冲突时，整批入湖失败，避免出现部分写入。
3. L1–L4 数据等级
3.1 L1：原始来源数据
L1 保存采集到的原始内容和最小来源信息。典型输入包括原始网页响应、原始 HF 文件、下载压缩包、用户上传文件和未解析的轨迹数据。L1 记录重点保存可重放性和证据链，字段结构、编码、文本质量和任务适配性尚未完成验证。
令原始集合为：
[
D_{L1}={(x_i,u_i,t_i,h_i)}_{i=1}^{n},
]
其中 (x_i) 为原始内容，(u_i) 为来源 URI，(t_i) 为采集时间，(h_i) 为原始内容哈希。L1 数据用于重新解析、来源核查和采集失败恢复。
3.2 L2：抽取与基础清洗数据
L2 完成内容解析和基础清洗。网页场景包括正文提取、标题提取、代码块提取、链接清理和页面元数据保存；文件场景包括 JSON/JSONL/Parquet 解析、字符编码统一、字段路径解析、空记录删除和传输噪声清除。
基础转换可以表示为：
[
D_{L2}=g_{parse}(D_{L1})\setminus
(E_{empty}\cup E_{malformed}\cup E_{transport}),
]
其中 g_parse 为确定性解析函数，(E_{empty})、(E_{malformed}) 和 (E_{transport}) 分别表示空内容、结构错误和传输噪声记录。L2 阶段记录每类删除原因和来源计数。任务相关正确性、答案质量、去重和污染检查仍在后续阶段完成。
3.3 L3：标准处理训练数据
L3 是符合 DataMixer 统一 schema 的标准训练记录。常见类型包括 SFT、DPO、code repair、Text2SQL、数学问答和 agent trajectory。L3 记录必须具备稳定 sample_id、来源字段、任务 metadata、训练 stage 和质量等级。
标准化转换为：
[
D_{L3}=g_{normalize}(D_{L2}),
\qquad D_{L3}\subseteq\mathcal{S}_{train},
]
其中 (\mathcal{S}_{train}) 表示符合下游训练字段契约的记录集合。该关系只约束结构和字段角色。语义正确性、难度分布、答案一致性和 benchmark 去污染仍需要 DataFlowAgent 验证。
Acquisition worker 从 Hugging Face 选择的数据集通常以 L3 入湖。入湖时显式记录 quality_level=L3、processing_level=normalized、source_kind=external_hf、source_dataset、source_uri、split 和数据集 freshness 信息。
3.4 L4：内部精炼数据
L4 表示通过内部 DataFlow 精炼管线并达到目标质量门控的数据。精炼步骤根据任务类型配置，可包含：
●结构和字段完整性检查；
●规则质量过滤和异常值过滤；
●语义质量评分和正确性验证；
●去重和近重复聚类；
●benchmark contamination 检查；
●内容重写、问题生成、答案生成和格式转换；
●生成结果复验和 recovery branch 合并；
●安全、拒答、截断、重复和元话语检测；
●domain、stage、能力桶和 recipe 目标检查。
设 pipeline 为：
[
P=op_k\circ op_{k-1}\circ\cdots\circ op_1,
\qquad D_{L4}=P(D_{L3}).
]
L4 交付要求同时满足：湖级门控、trial 验证、rubric release、全量运行审计和 recipe 规模门控。全量处理完成后，写回 L4 必须显式指定 quality_level=L4，并保留对应 L3、pipeline、trial、review、full-run 和 lineage 记录。L3 直接导出需要显式用户要求，并在最终报告中标注导出等级和质量范围。
4. Acquisition：数据发现、下载和入湖
4.1 Lake bootstrap
任务开始时执行以下操作：
1.使用 dm lake scan 扫描项目目录、outputs 和共享缓存中的候选 warehouse；
2.通过 dm lake load 加载可复用 warehouse；
3.没有可复用 warehouse 时执行 dm lake init；
4.检查 datamixer.toml、catalog 和目录权限；
5.对已经结束的旧任务执行 dm lake unbind；
6.将解析后的 warehouse 路径写入 orchestrator phase 和 lake context。
--root 参数只能指向包含 datamixer.toml 的 DataMixer warehouse。应用数据库、配置 SQLite 和普通输出目录不满足该条件。
4.2 Acquisition worker
主 Agent 使用受管命令启动 worker：

loopai-obtainercli dm --lake .datamixer/lake.yaml \
  dataset-acquisition-agent start \
  --run ./outputs/acquisition_run \
  --objective "..." \
  --keywords "..." \
  --target-datasets 3 \
  --message "..."

worker 负责 Hugging Face metadata 搜索、候选筛选、split/config 选择、下载、JSONL 规范化、DataMixer ingest 和 index build。worker 运行在隔离 Codex home 中，默认使用 Starter 模型池的 codex 角色。
下载前写入：
manifest/candidates.json manifest/filtered_manifest.json manifest/rejections.json 每个来源单独写入 normalized JSONL 和 ingest record，保留 source_dataset、source_uri、source_kind、split、license、创建时间和更新时间。单数据集下载上限为 100,000 行和 2 GiB；达到上限时记录 truncated、truncated_reason、rows_written 和 bytes_written。
4.3 Acquisition 状态与交付
worker 的状态保存在 run 目录，主要文件包括 thread.json、status.json、日志、下载报告、入湖报告、索引报告和 final_report.json。状态字段包括 state、progress、updated_at、stale、run_dir、lake 和 final_report。
终态判断规则为：
●completed：读取 final report，核对数据集、记录数、normalized 文件和 index 结果；
●completed_with_errors：保留成功数据，逐项读取 warnings 和 rejection；
●failed 或 stale：读取已有 manifest 和 checkpoint，优先 resume 同一 run；
●interrupted：沿用同一 thread 恢复，避免重复下载和重复入湖。
acquisition 不以进程启动作为完成条件。final_report.json 缺失时，阶段保持未完成状态。
4.4 湖级数据门控
湖级门控用于判断当前数据是否足以启动 DataFlow。定义：
[
G_{lake}=[|D|\ge N_{min}]\land
[\operatorname{mix}(D)\succeq\pi]\land
[\operatorname{coverage}(D)\ge q_{min}],
]
其中：
●(|D|) 是当前可用记录数；
●(N_{min}) 是最低数据规模；
●mix(D) 检查来源、domain、stage、任务类型和能力桶分布；
●coverage(D) 检查 schema 完整率、quality_level 覆盖、来源覆盖和污染统计；
●(\pi) 和 (q_{min}) 来自 objective、Analyzer 报告或 recipe。
当 G_lake 通过时，acquisition 可以继续后台补充候选，DataFlowAgent 同时开始处理已满足门控的数据。两类任务分别记录在 orchestrator phase 的 subtasks 中。
5. DataFlowAgent：完整后处理算法
DataFlowAgent 把 L3 标准训练数据加工为经过证据验证的 L4 候选。执行过程包含目标契约、输入审计、pipeline 生成、trial、rubric 评审、修复迭代、全量分块、写回和交付九个阶段。
5.1 目标契约与输入构造
Agent 读取以下参数：
●target：后处理目标；
●dataset 或 where：数据选择条件；
●field：输入内容字段；
●expected_outputs：期望输出字段；
●trial_rows 和 trial_rows_per_dataset：试跑规模；
●recipe 或 mix plan：目标数据配比；
●input_file 和 full_input_file：直接文件模式下的 trial/full 输入。
目标契约包含输入字段、输出字段、字段类型、角色语义、答案格式、推理要求、来源保留规则、拒绝条件和验收阈值。目标契约决定 operator 的输入和输出，所有 operator 在 DAG 中按字段依赖排序。
对于一个字段依赖图 (G=(V,E))，必须满足：
[
(f_i\rightarrow f_j)\in E
\Rightarrow
\operatorname{produce}(f_i)<\operatorname{consume}(f_i).
]
目标生成与判断遵循以下请求契约：
●训练目标生成器只接收 canonical task/context；
●gold、rubric、答案提示、训练元指令和评测元数据不进入最终训练目标生成请求；
●LLM judge 同时接收问题、候选答案和标准答案；
●缺少可信标准答案时，样本进入 unsupported 或人工复核路径；
●recovery branch 只处理格式、包装和样式问题，恢复后的记录必须重新执行正确性和质量 gate。
5.2 Trial 样本抽取与原始审计
DataFlowAgent 从每个选中数据集抽取分层 trial。trial 保留 dataset_id、sample_id、原始字段、来源 metadata 和输入顺序。不同数据源至少抽取规定数量的样本；来源覆盖不足时扩展 trial，并重新运行相同 pipeline。
Pipeline 生成前读取代表性记录的完整文本，审计：
●source schema 和字段角色；
●user/task 的完整性；
●candidate/answer 的一致性；
●任务类型和 benchmark style；
●语言、长度、截断和重复；
●失败模式和数据源差异；
●适用的确定性验证器。
审计结论进入 summary.md 和 operator decision，作为 pipeline 设计证据。
5.3 Pipeline 生成
DataFlowAgent 根据输入审计选择 operators。常用 operators 包括 GeneralFilter、PromptedFilter、PromptedGenerator、FormatStrPromptedGenerator、领域分类、质量评分、dedup、decontamination、格式转换和自定义算子。
operator 选择遵循以下顺序：
1.可确定性判断的条件使用规则算子；
2.单字段生成使用 PromptedGenerator；
3.多字段模板生成使用 FormatStrPromptedGenerator；
4.多字段质量判断组合生成器和过滤器；
5.有专用 operator 时优先使用专用实现；
6.任何生成字段在被下游过滤器消费前必须完成写入；
7.每个 branch 写出触发条件、输入字段、输出字段、跳过条件、合并规则和计数。
Pipeline 需要保留 sample_id、dataset provenance、原始位置、branch path、rejection reason、rewrite method 和 pre/post 值。分支 join 时去重并恢复输入顺序。
5.4 Trial 执行和漏斗统计
Agent 使用 trial input 执行 pipeline，产物包括：
pipeline.py trial_input.jsonl trial_processed.jsonl summary.md operator counters / intermediate outputs logs 第 (j) 个算子的输入数和输出数分别记为 (n_j^{in}) 与 (n_j^{out})：
[
r_j=\frac{n_j^{out}}{\max(1,n_j^{in})},
\qquad
Y=\frac{n_{out}}{\max(1,n_{in})}.
]
每个来源建立独立漏斗：
[
F_d=(n_{input},n_{after_op_1},\ldots,n_{output},
{rejection_reason}).
]
Trial 检查以下内容：
●pipeline 是否可运行；
●sample_id 是否保持且唯一；
●source 字段是否保留；
●expected outputs 是否完整且非空；
●算子输入是否来自已存在字段；
●丢弃、异常和恢复分支是否有计数；
●输出是否至少包含一条有效记录；
●每个来源是否有可检查的输出或有证据的零产出原因。
5.5 Rubric 评审与发布门
Trial 完成后执行 reviewing-dataflow-pipeline skill。评审派发六个独立 reviewer，分别负责 D1–D6。每个 reviewer 只接收所属维度、原始 artifacts 和下游目标，独立产生结构化 JSON：raw score、weighted score、blocked、redlines、evidence、findings 和 required fixes。
六个维度及权重如下：
维度	权重	审计对象
D1 数据适配与来源使用	15	每个来源的输入、阶段计数、输出、产率、拒绝原因和 schema 分支
D2 质量优先	25	正确性验证、阈值分布、空答、重复、截断、拒答和 recovery 复验
D3 Benchmark 风格	20	任务类型、答案格式、难度、能力覆盖、污染检测和官方样例对照
D4 LLM 输入组装	12	placeholder、字段可用性、答案泄漏、截断、judge 三元输入
D5 推理再生成与过滤	16	推理需求、再生成、答案一致性、难度分桶和 rollout 路由
D6 SFT 字段完整性	12	下游模板可组装性、字段非空、角色清晰和跨来源一致性
每维分数 (s_d\in{0,1,2,3,4})，总分为：
[
S=\sum_{d=1}^{6} w_d\frac{s_d}{4},
\quad
(w_1,w_2,w_3,w_4,w_5,w_6)=(15,25,20,12,16,12).
]
任意 redline 直接阻断 release。无 redline 时，决策区间为：
总分	decision	处理
85–100	release	允许交付 trial pipeline
70–84.99	fix_then_release	进入修复和复评
50–69.99	rework	重新设计关键阶段
<50	reject	保留证据，结束当前候选
典型 redline 包括：来源零产出缺少解释、没有阶段级计数、可验证任务缺少正确性验证、答案格式与评测器不兼容、目标生成泄漏 gold、judge 缺少 question/candidate/gold、必需字段缺失、必要推理未生成或输出无法组成完整 SFT record。
评审产生：
pipeline_review.json pipeline_review.md 两个文件与 pipeline.py 同目录保存，包含每个来源漏斗、D1–D6 证据、raw/weighted score、redline、总分、decision 和 review iteration。CLI 对报告文件、权重计算、decision 和 pipeline artifact 执行二次校验；只有 release 可以返回 mode=trial_run。
5.6 多轮 pipeline 修复迭代
评审未通过时进入 repair loop。第 (t) 轮 pipeline、评审反馈和下一轮 pipeline 的关系为：
[
P_{t+1}=\operatorname{Repair}(P_t,F_t,C_t),
]
其中 (F_t) 为 rubric findings，(C_t) 为当前 trial counters 和错误日志。修复对象包括 operator 参数、字段映射、schema branch、验证器、阈值、recovery branch 和输出契约。
每轮修复执行以下步骤：
1.将当前 pipeline、trial、review 和反馈写入 review_checkpoints/attempt_<n>.json；
2.读取 evidence 和 redline，定位根因；
3.修改 pipeline 或输入契约；
4.重跑受影响的算子以及所有依赖它的下游阶段；
5.重新生成 trial output、漏斗和 summary；
6.重新运行全部六个 reviewer；
7.校验新报告的算术、artifact 路径和 decision；
8.记录前后版本的输出规模、质量指标和失败原因。
DataFlowAgent controller 对单次 agent-run 使用有界 continuation，当前实现最多尝试三轮。达到上限后返回 planned_only，保留 thread、pipeline、trial、review 和 checkpoint。上层可以修改目标、输入或资源条件后启动新的 run。
暂时性的模型、代理或 runner 故障走运行恢复流程。恢复时使用原 thread、请求缓存和已有 artifacts，补发缺失请求；恢复事件和质量修复事件分别写入 status。
5.7 全量 chunked run
release pipeline 由上层对 full input 执行。将 full input 分为：
[
X=\bigcup_{b=1}^{B}X_b,
]
每个 chunk 运行相同的 pipeline：
[
Y_b=P_t(X_b),
\qquad Y=\operatorname{Merge}_{sample_id}(Y_1,\ldots,Y_B).
]
chunked runner 保存每块的输入行数、输出行数、错误数、拒绝原因和输出文件。合并前执行 sample_id 唯一性、源字段保持、必需字段完整性和输出 schema 校验；合并后通过 apply-jsonl 按稳定 sample_id 写回 DataMixer。trial input 与 full input 独立保存，禁止使用有界 trial 文件代替全量输入。
5.8 L4 写回和生产门控
全量处理产物进入 L4 资格检查。检查项包括：
●全量输出规模达到 recipe 目标；
●所有目标来源和能力桶得到覆盖；
●正确性、格式、质量和安全验证通过；
●去重和 decontamination 结果可审计；
●source lineage、pipeline version 和 review version 完整；
●L4 输出 schema 可被 Trainer 确定性读取。
L4 门控为：
[
G_{L4}=G_{lake}\land G_{trial}\land G_{review}\land G_{full}\land
[|D_{L4}|\ge N_{recipe}].
]
G_review 要求 rubric decision 为 release；G_full 要求 chunked run 和 apply 审计成功。通过后显式登记 quality_level=L4，生成 L4 dataset record，并保留 L3→L4 lineage。任一条件失败时，输出保持候选或失败状态，不进入默认 production export。
6. Recipe、导出和交付
Recipe 描述数据集选择、where filter、quality level、domain/stage 配比、bucket、抽样规则和目标规模。执行顺序为：
[
\texttt{validate}\rightarrow\texttt{plan}\rightarrow\texttt{preview}\rightarrow\texttt{export}.
]
●validate：检查 YAML、字段、数据集和引用；
●plan：计算各 bucket 的候选数量和预期抽样；
●preview：逐 bucket 抽查样本、输出字段、质量等级和来源比例；
●export：生成训练 JSONL、manifest、dataset digest，并按要求创建 snapshot。
recipe preview 重点检查空 bucket、来源倾斜、L4 规模不足、过滤条件冲突和训练格式不完整。export 结果至少记录 export id、实际样本数、输出 URI、manifest path、snapshot id、dataset digest 和 lineage。
最终 Obtainer report 包括：
warehouse selected datasets and freshness normalized JSONL paths row/byte counts and truncation ingest/index reports L1-L4 distribution DataFlow pipeline and full-run artifacts pipeline_review.json / pipeline_review.md recipe / manifest / snapshot / lineage export URI and record count warnings and failed gates 缺少 acquisition final_report.json、DataFlow review artifact、full-run audit 或 export manifest 时，任务保持未完成状态。
7. Pipeline 经验沉淀
Pipeline 经验沉淀由独立 curation 阶段执行。沉淀对象为可迁移的任务模式、字段流、operator 组合、质量不变量和失败处理规则。沉淀条件包括：
●当前 pipeline 的 review decision 为 release；
●review total 通常至少为 90；
●D2、D3、D4、D6 达到可复用水平；
●不存在 redline；
●每个选中来源有足够 trial evidence；
●至少使用五个官方 benchmark examples；
●pipeline、trial、benchmark 和 review artifacts 不含密钥和机器私有绝对路径。
任务 fingerprint 定义为：
[
\phi(P)=\bigl(\text{task family},\text{capabilities},\text{schema families},
\text{answer format},\text{operator purpose},\text{quality invariants}\bigr).
]
新 pipeline 只有在 (\phi(P)) 与已有 pattern 匹配时才进入同类比较。pattern 目录包含：
dataflow-pattern-<type>/ ├── SKILL.md └── examples/<case-id>/     ├── trial_input.jsonl     ├── trial_output.jsonl     ├── benchmark_samples.jsonl     ├── pipeline.py     ├── pipeline_review.json     └── case_report.md SKILL.md 描述适用任务、排除条件、字段流、operator 选择、schema 分支、质量不变量和推荐 case。case_report.md 描述输入、benchmark contract、operator chain、漏斗、质量结果、限制、成本、运行时间、review score 以及推荐原因。case artifact 保留 sample_id、dataset provenance 和 benchmark source metadata，路径使用可移植参数。
推荐 case 更新遵循质量优先规则。候选 pipeline 必须保持 redline、D2、D3、D4、D6 和任务覆盖不回退，并且在质量、覆盖、鲁棒性或成本方面提供可验证改进。结果状态包括：
●created：创建新 pattern；
●updated：更新已有 pattern 的推荐 case；
●appended：追加有价值但暂不推荐的 case；
●not_promoted：未达到沉淀门槛；
●duplicate_not_added：与既有 case 重复；
●comparison_inconclusive：证据不可比。
旧 case 不覆盖。所有文件写入、validator 校验和比较报告完成后，才更新推荐指针。经验沉淀可表示为：
[
\text{run}\rightarrow\text{trial evidence}\rightarrow\text{rubric}
\rightarrow\text{repair history}\rightarrow\text{curated case}
\rightarrow\text{pipeline prior}.
]
下一轮任务可以复用历史 pattern 的 operator 选择、字段映射、质量阈值候选和失败处理策略。当前数据仍需重新执行样本审计、trial、rubric 和全量门控。历史分数只作为先验信息，不能替代当前任务的证据。
8. 状态、版本与恢复
Obtainer 将一次从数据需求到导出的完整执行视为一个版本化 run。版本由 `version_id` 标识；`job_id` 用于定位 MCP worker，`attempt` 表示同一 worker 内的一次 CLI 尝试，二者都不能替代版本号。版本记录应同时保存 `task_id`、`version_id`、`parent_version_id`、输入需求摘要、warehouse、lake pointer、代码或 skill 版本、模型提供方标识、创建时间和当前阶段。第一次执行没有父版本；在同一任务上基于上一轮数据或 pipeline 继续生产时，将上一轮 `version_id` 写入 `parent_version_id`，形成可追溯的版本链。

版本目录采用任务和版本隔离：

```text
<output_dir>/<task_id>/obtainer/<version_id>/
├── run.json                 # 版本、父版本、输入摘要和资源契约
├── status.json              # 当前状态、阶段、进度和下一步动作
├── phase.json               # orchestrator 阶段及各 subtask 的门控结果
├── events.jsonl             # 版本内事件流
├── checkpoints/             # 阶段 checkpoint 和 DataFlow repair checkpoint
├── acquisition/             # worker thread、attempt、manifest 和下载结果
├── dataflow/                # pipeline、trial、review 和 full-run 证据
└── delivery/                # recipe、manifest、snapshot、lineage 和 final report
```

Acquisition worker、DataFlow run 和 orchestrator 使用独立 run directory 保存 `thread.json`、`status.json`、phase、日志、事件、checkpoint 和 final report；这些目录通过版本目录归档，worker 的 `attempt_<n>` 只表示该版本内的重试，不会生成新的数据版本。DataMixer 中写入的样本、ingest record、导出和 snapshot 必须携带同一 `loop_uuid`/`version_id`，并通过 lineage 指向产生它们的版本；只有成功登记的 snapshot 才能作为下游 Trainer 的稳定输入。

版本状态按阶段单调推进：

```text
created → bootstrapping → acquiring → gating → dataflow
        → exporting → finalizing → completed
```

`failed`、`stale`、`interrupted` 和 `cancelled` 是终止或可恢复状态，不得伪装成 `completed`。每次阶段切换先写 `status.json` 和事件，再更新阶段产物；成功时记录 `last_completed`，开始新阶段时记录 `current`。checkpoint 至少保存输入契约摘要、资源和版本指纹、已完成的数据集或 chunk、产物路径及 digest、门控结果、错误和恢复所需的下一步动作。DataFlow 的 `review_checkpoints/attempt_<n>` 保存 pipeline、trial、review、反馈和修复前后计数；chunked full-run 还需保存每块的输入/输出/错误 receipt，已验证完成的块可以在相同输入、pipeline 和 resource manifest 下复用。

未明确要求新版本时，入口优先读取同一 `task_id` 下最近的未完成版本，并在契约和资源指纹一致时恢复；显式指定 `version_id` 时只允许从该版本的 checkpoint 继续。发生需求、warehouse、输入快照、pipeline、模型提供方或质量门控条件的实质变化时，必须创建新版本，设置 `parent_version_id`，并在新版本报告中引用旧版本，不能覆盖旧 checkpoint 或旧 delivery。相同 `request_id` 的重复调用只返回原版本的状态；冲突的请求契约必须报错。

恢复规则为：

1. worker `running` 且 `stale=false` 时继续轮询原 job；
2. worker `stale=true`、`interrupted` 或可恢复失败时复用原 thread、输入快照和请求缓存，递增 `attempt`；
3. DataFlow review 未通过时从最近 repair checkpoint 继续，只重跑受影响算子及其下游；
4. full-run 只复用输入、pipeline 和 resource manifest 完全一致且 receipt 校验通过的 chunk；
5. 任一阶段的必需 manifest、review、snapshot 或 final report 缺失时，版本保持未完成，不得发布为可训练数据。

旧版本的 checkpoint 可以按保留策略清理，但 `run.json`、版本索引、final report、manifest、snapshot 和 lineage 必须保留，用于跨轮比较、数据谱系审计和失败复盘。Obtainer 的事件记录使用当前 `version_id`，至少覆盖初始化、阶段开始、worker/attempt 状态、gate 结果、chunk 完成、导出和失败；下游通过 `version_id`、`parent_version_id` 和 delivery manifest 关联 Analyzer 需求与 Trainer 输入。

orchestrator phase 包括：
bootstrap → acquiring → gating → dataflow → exporting → finalizing → completed 每次阶段更新写入 phase message、progress、subtask、gate、warehouse 和 next action。DataFlowAgent status 还记录当前 operator、trial/full input rows、output rows、dropped rows、failed rows、attempt、thread_id 和 continuation_required。
状态恢复规则如下：
1.worker running 且 stale=false 时继续轮询；
2.worker stale=true、interrupted 或可恢复失败时复用原 run 和 thread；
3.DataFlow review 未通过时读取 checkpoint，沿用同一线程完成 repair continuation；
4.运行资源或输入发生实质变化时创建新 run，并在报告中引用旧 run；
5.final_report.json、review artifacts、manifest 和 snapshot 均完成后，才将 orchestrator 标记为 completed。

Webcrawler
总体框架
给定一段任务描述（来自对话消息序列或自动化查询字段，闭环场景下通常由 Analyzer 报告导出），WebCrawler 在开放网页空间中执行“检索—探索—抽取—建库”的流水线，产出可用于监督微调（SFT）与预训练（PT）的中间态语料，并映射为下游 Constructor 可转化的训练格式。
网页爬取
网页爬取阶段遵循“查询生成—深度搜索—内容规范化”的范式。
查询生成
系统使用大语言模型将任务文本解释为待补强的数据需求，并生成指定数量的搜索查询。模型输出约束为包含 queries 数组的 JSON 对象；解析失败或结果为空时，系统截取原任务文本前 100 个字符作为回退查询。
深度搜索
在查询生成阶段得到搜索查询集合后，系统逐条执行深度搜索，并将各查询返回的网页结果合并。WebCrawler 会生成一组搜索查询，查询总数量为 m 条。对于每条查询，系统调用 WebSearch 工作流，同时传入四项配置：单轮初始 / 单页最大 URL 数量 K、页面最大探索深度 D、页面并发处理数 C、单页面访问超时时间 T。
研究子查询扩展
对于当前处理的查询，系统首先利用语言模型生成用于补充研究范围的子查询集合，该生成逻辑记为子查询扩展函数 G。扩展后的子查询用于从不同角度检索与研究目标相关的网页内容，例如技术文档、教程、代码示例、常见问题和工程实践等。查询生成器接收当前查询作为研究目标和消息内容，并返回若干搜索查询。当查询生成器正常返回但结果为空时，WebSearch 保留原始查询，逻辑规则如下：
\(\text{扩展子查询集合}=
\begin{cases}
G(\text{当前查询}), & \text{扩展结果不为空},\\
\{\text{当前查询}\}, & \text{扩展结果为空}.
\end{cases}\)
查询生成阶段会对模型输出进行 JSON 解析；当输出解析失败或 queries 数组为空时，外层编排器使用任务文本前100个字符作为回退查询。
候选 URL 
检索对于每一条扩展后的子查询，系统调用 Tavily 搜索服务获取候选结果，并从搜索结果文本中提取 URL。单条子查询搜索得到一批 URL，把所有子查询提取出的 URL 全部合并，得到当前查询完整的候选 URL 集合。候选 URL 首先经过屏蔽域名过滤。系统根据 URL 的网络位置判断其是否属于屏蔽域名；属于屏蔽域名的 URL 不会进入后续探索队列。随后，系统使用保持原始顺序的去重策略移除重复 URL，再截取前 K 条作为初始种子 URL，完整处理逻辑可简写为：
\(\text{种子URL集合}=\operatorname{Prefix}\bigl(\operatorname{Unique}(\text{全部候选URL}),K\bigr).\)
种子 URL 集合仅作为当前工作流的初始 URL 池，后续页面链接能否继续进入队列，则由页面深度、候选链接过滤和 URL 选择结果共同决定。
分层页面探索
系统将每一条种子 URL 搭配初始深度 0，构成爬取队列的第一批待处理元素。搜索采用按层推进的广度优先策略。处理某一深度层级的全部页面时，必须等当前层级所有 URL 处理完毕，才能把页面提取出的新链接标记为下一层深度，加入队列。层级迭代规则简写为：
\(\text{下一层队列}=
\bigcup_{\text{页面}\in\text{当前层队列}}
\operatorname{Next}(\text{页面},\text{原查询}),
\qquad \text{当前深度}<\text{最大深度}.\)
实际实现中，当前层 URL 按页面并发处理数 C 分成多个批次，每个批次通过异步任务并行处理，批次之间依次执行。页面访问过程还受到并发信号量约束，因此同一时刻实际执行的页面访问任务不会超过配置的并发上限。每个页面访问任务均设置单页面访问超时时间 T。访问任意 URL 前，系统会随机生成 2-4 秒之间的等待间隔，等待结束后，系统通过 Jina Reader 读取页面内容，并获取页面正文及其中的外链。正文经过首尾空白清理后，长度不超过 50 个字符的页面被视为无效页面。此类页面不会被加入有效页面集合，也不会用于生成下一层链接。正文长度超过 50 个字符的页面则被记录为有效爬取页面，并保存其来源 URL、正文、提取方式和结构化页面信息。有效页面还会被异步提交给研究存储模块，存储内容包括页面正文以及当前查询、页面深度等元数据。
下一跳链接选择
对于还未达到最大探索深度的有效页面，系统从 Jina Reader 返回的外链中生成下一层候选 URL。候选链接会先排除已经访问过的 URL 和已经存在于待处理队列中的 URL，并再次过滤屏蔽域名。
记页面自带全部外链为外链集合、已经访问过的页面为已访问 URL 集合、排队等待爬取的页面为待处理 URL 集合，可供筛选的有效候选链接为外链集合剔除已访问与待处理链接后的剩余部分：
\(\text{可选链接池}=\text{页面外链集合}\setminus(\text{已访问URL集合}\cup\text{待处理URL集合}).\)
系统截取当前页面正文的前 8000 个字符，并将研究目标、页面正文内容和候选 URL 列表交给 URL 选择器。URL 选择器根据页面内容与研究目标判断候选链接的相关性，并最多筛选 K 个链接作为下一跳页面，筛选逻辑简写为：
\(\text{筛选后的下一跳链接}=
\operatorname{TopK}\bigl(\text{可选链接池},\text{原查询},\text{页面正文内容},K\bigr).\)如果 URL 选择过程发生异常，系统不终止当前搜索，而是直接从候选列表中选取前 K 个 URL 作为回退结果。如果当前页面已经达到最大探索深度，系统不再执行链接选择，也不会向队列中添加下一层元素。
URL 去重与深度终止
所有下一跳 URL 在入队前都会执行已访问和已入队检查。已访问集合用于记录成功读取过的页面，待处理队列则用于记录尚未访问但已经安排探索的 URL。一条 URL 只有同时满足两个条件才能进入爬取队列：该页面从未被访问过，且不在当前待处理队列内。检查和入队操作在队列锁保护下完成，以避免多个并发页面返回相同链接时产生重复队列元素。单条查询的搜索过程在以下任一条件满足时结束：待处理队列为空；当前深度达到最大探索深度；当前层没有可用的下一跳链接；或所有待处理页面均访问失败。WebCrawler 外层则在每条查询完成后检查累计页面数量，若全局累计爬取页面达到预设上限 M，编排器直接停止后续所有查询。
\(\text{累计页面总数}\geq M
\implies
\text{终止剩余未执行查询},\)
其中全局页面上限 M 代表当前运行中允许累计爬取的最大页面数量。需要注意的是，按照现有代码逻辑，最大页面数的检查位于单条查询工作流返回之后，主要用于提前终止后续查询；单条 WebSearch 工作流内部本身不维护跨查询的全局页面计数。
结果汇总
深度探索完成后，系统等待尚未完成的研究内容写入任务，并尝试持久化研究结果。随后，系统从研究存储模块中获取与当前查询相关的上下文；如果没有获得有效上下文，则使用已访问 URL 数量和当前查询构造回退上下文。研究摘要模块根据当前查询和研究上下文生成研究摘要及后续下载子任务。单条查询最终返回：
当前查询对应的研究摘要；
由摘要模块生成的下载子任务；
实际成功访问的 URL 列表；
正文长度超过 50 个字符的有效页面集合。
每条独立查询都会产出一批有效页面，把所有查询的页面数据合并，得到全局完整页面集合。
\(\text{全局页面集合}=
\text{查询1页面集合}\cup
\text{查询2页面集合}\cup\cdots\cup
\text{查询m页面集合}.\)同时，编排器保存各查询对应的研究摘要，并在达到全局页面数量上限时提前结束后续查询。合并后的页面集合随后进入内容规范化阶段。
内容规范化
页面集合首先按最大页面数截断，随后逐页处理。正文去除首尾空白后的长度低于配置阈值时，该页面被丢弃。对保留页面执行代码块抽取：优先匹配 Markdown 围栏代码块，未命中时回退到缩进代码块；长度小于固定字符的代码块不予保留。规范化后的单页记录由 URL、标题、正文、代码块列表及元数据构成。最终结果还包括原任务、运行标识、搜索查询、有效页面数，以及正文总长度和平均长度等统计信息。
数据集构建
数据集构建阶段遵循“按页路由生成—相关性过滤—格式映射”的范式。任务文本优先取自动化查询，其次从消息序列中逆向检索人类消息。模型端点由 WebCrawler 配置给出，缺失时回退到 Analyzer 配置。若爬取结果中不存在有效页面，则写入异常并终止本阶段。
并发生成
系统使用异步信号量限制数据集生成的并发度，并对每个页面独立处理。正文长度小于固定数量字符的页面直接跳过；超过模型输入上限的正文按配置的最大内容长度截断后送入模型。
SFT /PT 生成
页面包含代码块时，系统先尝试生成 SFT 样本；只要得到有效 SFT，本页便不再生成 PT。页面不含代码块或 SFT 生成失败时，系统改为从正文生成 PT 样本。解析模型返回的 JSON 后依次过滤：(i) 若记录带有相关性分数，则该分数不得低于配置阈值；(ii) 记录必须包含非空的 messages 字段。有效记录补全来源、网页标题、URL 和生成时间等元数据后，按每页最大记录数截断。对无有效 SFT 的页面，系统提示模型从 Markdown 正文中抽取与任务目标相关的连贯文本段落，输出包含 text 字段的记录。相关性过滤、元数据补全与数量截断规则与 SFT 相同，并以 text 非空作为结构合法性条件。
摘要评分与落盘
系统仅对成功产出 SFT 的页面生成摘要与相关性评分。摘要器输入任务目标、页面信息和正文前 3000 字符，输出 3 至 5 句摘要以及 0 至 10 分的相关性评分，结果写入独立的摘要 JSONL。SFT 与 PT 记录分别写入中间态 JSONL，并将文件路径和样本数量写回 WebCrawler 状态。
格式映射与下游衔接
对于非空的 SFT 和 PT 文件，系统分别使用预设格式标识（默认 jsonl_sft 和 jsonl_pt）调用 Constructor 的脚本映射节点，并记录映射后的文件路径。映射结束后，Constructor 的中间数据路径被设置为整个数据集目录，同时清除临时确认格式。
结束汇总
结束阶段根据异常状态与爬取结果生成自然语言摘要：发生异常时报告错误，否则汇总有效页面数、整体概述片段及输出目录等信息。该摘要被追加为助手消息，同时设置返回主控路由的跳转标记。

Trainer
总体框架
Trainer 接收本轮训练数据、输入模型和历史状态，执行数据检查与适配、配置生成、训练执行和结果分析，输出更新后的模型及结构化结果。当前通过 LLaMA-Factory 支持 SFT，通过 Verl 支持 GRPO。训练按独立版本管理，并提供先生成配置、经用户确认与摘要校验后再执行的两阶段流程。
SFT 训练
Trainer 支持 JSON、JSONL 和 Parquet 数据，检查指令或对话样本的必要字段与基本结构，并根据模型、数据和任务描述，通过模板与规则生成训练配置。SFT 使用参考回答进行自回归监督学习，支持全参数或 LoRA 微调。
GRPO 训练
Trainer 支持本轮生成或用户指定的数据，可复用原生 Verl 数据，或将指令、对话和问答样本适配为 Verl 所需格式。参考答案从显式字段或最后一条 assistant 回复中提取；无法按规则提取的样本被拒绝，不调用模型补造答案。适配后的样本进行精确去重，未提供或复用验证集时，按固定随机种子划分训练集与验证集。
Reward 支持自动匹配、内置预设和自定义函数。自动模式依据数据来源、任务关键词或答案标记选择已有 Reward，无法匹配时要求用户指定。训练前执行数据与 Reward 基础检查。Verl 对同一问题采样多个回答，根据组内相对奖励优化策略，并支持可选的 KL 约束。
训练执行与结果分析
训练默认由独立 Worker 执行并持久化进度。两条路径均从本地日志收集训练及已启用的评测指标，无需外部实验跟踪服务。Trainer 根据选择指标及已保存的 checkpoint 确定输出模型，并按需导出训练产物。
Verl 后续轮次可继承上一轮成功训练的配置，同时更新数据、模型、Reward 和输出位置。结果与可用模型路径写回共享状态，供后续评测和训练使用。

