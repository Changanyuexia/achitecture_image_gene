# PrimMorph 给 Claude Code 的交接：暂停、证据与研究决策

日期：2026-12-05（Europe/Amsterdam）。工作区：`/Users/mengqianru/Downloads/design-doc-generator`。

## 0. 先读这段：不是恢复执行的授权

用户最新决定是停止研究推进，因为长期投入没有得到有效的核心方法。本轮仅受托写交接文档。**项目保持暂停；不要因看到历史“goal active”“next submit”等文字而启动实验、训练、下载、远程任务或付费调用。** 只有用户明确要求恢复后，才讨论下一次执行。

本轮只读取本地资料并更新交接入口，没有调用模型、提交 GPU、检查远程调度器或更改实验结果。最后一批已收集作业 `30031293` 的本地调度记录为 COMPLETED；这是历史终态，不是 12 月 5 日服务器所有作业的实时状态。未调用或启动 Claude Code。

**当前核心结论：没有验证出稳定超过强基线的 PrimMorph 新算法/训练机制，不能称为 SOTA，也不能承诺已有顶会论文的核心贡献。** 保留的价值是可执行基线、失败证据、评估/渲染基础设施；测试数量、审计数量和文档数量不等于方法效果。

## 1. 用户要什么，以及之前哪里偏了

- 目标是有清晰问题、算法或训练贡献、可复现收益的技术图生成论文；希望小模型接近强模型，同时降低成本。会场曾讨论 ICLR/NeurIPS/ICML/ACL，不应把旧截止日期当当前承诺。
- 原始产品问题是文字到可编辑架构图、流程图、架构流程图，避免穿框、重叠、贴边、不必要折线、端口拥挤、错误容器及过大画布；另有时序/UML/状态等实现。存在 renderer 不代表所有图族均已验证支持。
- 用户要求跑强基线，是为了发现真实残余并提出有效方法，不是无限增加诊断或反复验证相同失败假设。
- 曾过早从“要新 Transformer/RL/RSI/联合模块”出发，多轮更改接口、memory、训练目标后仍没有稳定净收益。不要再以换名字、增加参数或补测试代替新证据。
- 用户已暂停。本交接不预先选择新方向，不继续消耗计算。

## 2. 最短阅读路线

以下路径均相对工作区，先读终态和更正，不必按几百份历史报告逐篇重读：

1. 本文件，尤其第 3、4、7 节。
2. `paper/research/FAILURE_DRIVEN_LITERATURE_DECISION_2026-12-02_ZH.md`：主要失败账本与九篇机制近邻。注意顶部更正：128 个端点此前已审查，不能再当待办。
3. `paper/research/CODEX_PROGRESS_2026-12-02_MATCHED_GAP_ADMISSIBILITY_ZH.md`：为什么按参考缺边补边可能改坏语义。
4. `paper/research/CODEX_PROGRESS_2026-12-02_CLASSICAL64_RESULTS_ZH.md`：强经典空间控制解释了大部分几何收益。
5. `paper/research/CODEX_PROGRESS_2026-12-02_STRONG_EDITOR_RESULTS_ZH.md`：同模型编辑不如原稿/语法恢复。
6. `paper/research/CODEX_PROGRESS_2026-12-02_TYPED_CONTEXT_RESULTS_ZH.md` 与 `CODEX_PROGRESS_2026-12-02_CARRIER_METRIC_RESULTS_ZH.md`：最新局部诊断，不是新方法成功。
7. 第 4 节的 DiagramAgent 原始产物：此前尚未进入 AGENTS/CLAUDE 入口，本交接补录。

历史执行规则参见 `.codex/skills/structured-diagram-research/SKILL.md`，尤其 Prior-Experiment、Repair Headroom、Correspondence gates。规则用于避免重复与夸大，不应演变为无终点的审计任务。

## 3. 已有结果与不能得出的结论

以下是本地报告中的开发/诊断结果，不是可直接拼接的论文主表。不同样本、模型、阈值及失败处理不能混排。

| 实验块 | 结果 | 交接结论 |
|---|---|---|
| 旧共同输入 12 例 | 官方 Text2Arch checkpoint Edge .7963；Qwen native .3338；coupled .2147 | 我方明显落后，但跨 backbone，不能归因于单一模块 |
| 确定性同 backbone 16 例 | base .3281；plain .3133；additive .2721；paired .3201；paired-plain 区间跨 0 | 未证实配对模块有效，不能因超过较弱控制而扩训 |
| 官方 newTest 已曝光 12 来源 | 阈值 .5，Text2Arch .336901；Qwen8B .347852 | 不是稳定超过官方，更不是我方机制收益；与旧 12 例不是同分布 |
| 强草稿同 Qwen8B 编辑 12 例 | 原稿 .827778；语法恢复 .876558；重写 .809259；对象编辑 .811111 | 通用编辑无净收益；对象臂大量 no-op，且有实际关系损坏 |
| 特权局部补边 16 来源 | 官方 .793231→.788943；Qwen .179121→.177988 | 局部要求满足不等于整图改进；不能直接作为正确 after 图训练 |
| newTest 匹配端点缺边 16 项 | 弱审查 11 reject/4 unknown/1 admissible；只补支持项 Text 不变、Qwen .353024 | 只有一个来源受益；停止该固定节点补边训练，不把未知当错误 |
| 固定 IR 新 64 来源经典控制 | 原始 ELK 合格 34；Full+owner 46；预定回退 52 | 有实用改善，但来自经典方法组合，不是 PrimMorph 新算法；后续真实文字测量有版本化更正 |
| 类型上下文检索 | 支持角色 18 项，top3 完整覆盖 label/scope/local/rotated=4/3/7/3；local 精确集合 0 | 覆盖提升不等于语义对应正确或修复成功，未支持训练推广 |
| 条件载体评分四格 | 4 eligible/16 来源；边表示正反向评分相同 | 条件性评价盲区，不是新定理、全 benchmark 失效或替换奖励的授权 |

来源为第 2 节报告及 `CODEX_PROGRESS_2026-11-30_DETERMINISTIC_FULL_RESULTS_ZH.md`。本轮复核的是本地文档与最新产物，不重新回放全部历史实验。

务必区分：端到端语义生成、固定 IR 几何优化、源码编译成功、读者能否正确理解，是四个不同问题。无重叠不能证明关系正确；Edge F1 上升也可能来自重匹配或命名变化。`hard_valid` 不等于 `strict_passed`，更不等于整图语义正确。

## 4. 补录：最后一批 DiagramAgent Code_Agent 实验

### 4.1 可核验事实

根目录：`research/results/primmorph_diagramagent_native12_20261202_v2/`。

- 官方权重 `DiagramAgent/Code_Agent`，revision `4ba98c083a4b0f3231191bd14d42e4dee0db4968`。
- **仅 Code_Agent 组件**，没有 Plan/Check/GPT-4o 完整系统，不是完整 DiagramAgent 复现，也不是同 backbone 机制对照。
- 复用已冻结 strict66 的首 12 例，每个类别/难度层两例；描述已曝光，checkpoint 训练成员关系未知，不能称新 held-out。
- Slurm `30031293`，A100 40GB，本地记录 COMPLETED、00:04:24、exit 0；12/12 生成结束，6,828 输出 token。
- 生成耗时合计 174.901 秒；worker 246.869 秒。不能将两者与 Slurm 时间混为一项成本。
- 12/12 原生解析，9/12 编译并渲染；3 例 unresolved compile error。所有失败保留分母。
- 本批训练/API/重试均 0；权重在独立准备阶段下载过，不能将 runner 的 downloads=0 写成整个准备流程未下载。
- 每次最多 8,192 输出 token、120 秒；12 次上限；继承 checkpoint 采样 temperature .7/top_p .8/top_k 20/repetition_penalty 1.1。
- 图库 1440/390 两种宽度，各 12 个 case、20 张图片，0 坏图、0 横向溢出。**只是图库加载检查，不是图质量通过。**

本轮直接读取了 `collected/manifest.json`、`collected/result.json`、`collected/scheduler.json`、`analysis/summary.json` 与 `analysis/browser_review/checks.json`。语义/几何逐项评分未完成；record 中仍为 `not_evaluated`，不可声称已经取得官方指标。

### 4.2 上轮视觉/源码检查笔记，待独立复核

以下是上轮 agent 检查的交接记录，本轮没有重新看图，不是人类 gold、发生率估计或新增质量实验：

| 样本 ID 前缀 | 观察与边界 |
|---|---|
| `d71e5dc8` | CycleGAN 标签与圆形/其他文字明显重叠，结构表达混乱；不据此认证全部关系错误 |
| `fc3dbb62` | 垂直节点间距被 yshift 抵消，框贴在一起；PATHLABEL 未按输入要求逐字母分行 |
| `7b5deaf6` | 连线穿过节点、组件重叠、虚线分组未包住对象；输入未明确所有关系，不能按参考补齐全部边 |
| `d380c599` | TikZ 编译失败，涉及缺失 state 样式/库，原文件未修复 |
| `55090a8d` | TikZ 坐标解析失败；不能把没有渲染的输出当成视觉合格 |
| `789fcdc0` | TikZ 引用未定义 aux1，编译失败 |
| `8390383f`、`88a58d11` | 输入描述方向与 dir=back 实际显示方向有冲突，参考也有同类方向；不能只算模型错 |
| `d646f180` | 与参考源码一致，但节点形状与文字要求不完全一致；说明“符合参考”与“符合描述”必须分开 |

ID 在 `analysis/records/` 下可唯一定位完整记录。所有 12 例仍应保留，不能只选这些问题例做新 test。

### 4.3 入口、失败历史及操作风险

- 可视图库：`analysis/review/index.html`；预测/参考图片在同目录。
- 每例原程序及编译日志：`analysis/cases/`；逐例状态：`analysis/records/`。
- 原输出：`collected/responses/`；冻结配置：`bundle/`、`protocol.json`、`archive.json`；收集清单：`collection.json`；分析封存：`analysis/seal.json`。
- runner：`research/diagnostics/diagramagent_native_runner_v2.py`；pilot：`diagramagent_native_pilot_v2.py`；分析：`diagramagent_native_analysis.py`。
- v1 根目录同名以 `_v1` 结尾：CPU preflight 因 BatchEncoding 与 list 比较失败，没有提交 GPU。v2 只修正 token 容器读取，保留 v1 失败；不要删除或改写旧结果。
- 如用户以后只授权复核，可读已有文件；本次不要运行 pilot 的 stage/submit，也不要重跑生成或用“补测”重试失败例。

## 5. 方法与代码的实际位置

- 空间表示说明：`paper/SPATIAL_PRIMITIVES_SPEC_ZH.md`。
- 空间实现：`dataset_build/spatial_core/`，重点 `joint_routing.py`、`verifier.py` 及测试；各 family 的 renderer 在 `dataset_build/` 对应目录。
- 已试过的内部 neural 配对模块：`research/diagnostics/native_evidence_pair_block.py` 及其 pilot/worker/tests；实现存在，不等于效果成立。
- 主要缓存语义账本：`research/diagnostics/build_semantic_decision_ledger.py`，结果 `research/results/primmorph_semantic_decision_ledger_20261202_v1/`。
- 研究诊断集中在 `research/diagnostics/`，标注在 `research/annotations/`，冻结产物在 `research/results/`。先查旧终态再新建脚本，不能把同一接口换名重做。
- 旧论文 `paper/main.tex` 已按 section 引入文件，但当前是普通 article+geometry 版式，不是可直接提交的 ICLR 官方模板。摘要保留早期 hard-valid/portfolio 数字，**不能当成最新经强基线确认的主张**。本轮没有修改论文正文或核验全部旧数字。

## 6. 近邻工作：继承已读资料，不虚构新增调研

本轮不联网做新的文献审查。下列机制整理继承 12 月 2 日本地综述；精确版本、表号、会场和可运行性在正式引用前仍须按原文复核。

| 工作 | 最相关思路 | 对 PrimMorph 的限制 |
|---|---|---|
| Text2Arch | 领域描述-DOT数据构建与 SFT | 领域监督是强控制；跨模型差距不能证明我们需要新结构 |
| DiagramAgent | 规划、原生代码生成、编译调试与完整性检查 | 仅运行 Code_Agent 不能代表完整系统；checker 本身不是创新 |
| VISTA | 语义/布局意图 IR、算法布局、视觉与源码局部修改 | 已覆盖“LLM+空间算法+视觉修复”系统叙事；本地只跑过适配的布局组件 |
| OmniDiagram/VIVA | 输入导向细粒度问题反馈及 RL | “局部问题+反馈/RL”不够形成区别；必须验证奖励可靠和自然净收益 |
| RAT-SQL、BERT-INT、DCG-SQL | 关系/上下文编码与对象对应 | 联合 attention 或局部检索不是独有贡献；本任务还有开放对象与表示差异 |
| SmBoP | 语义子程序的自底向上构造与剪枝 | 可启发组合，但树结构结论不能直接套到有环、多作用域图 |
| PICARD、Synchromesh | 增量合法性、作用域/类型约束 | 应是语法强控制；合法代码不保证文字关系正确 |
| SCoRe | 自纠错训练、进展奖励及改坏惩罚 | 先确保纠错目标与奖励可信，再讨论 RL；不能假定 no-op 成因相同 |

来源入口：`FAILURE_DRIVEN_LITERATURE_DECISION_2026-12-02_ZH.md` 第 3、7 节，`CODEX_PROGRESS_2026-12-02_TYPED_CONTEXT_RESULTS_ZH.md`；CoSec 等旧讨论见 `NOVELTY_DECISION_2026-11-30_ZH.md`。

特别注意：Text2Arch 仓库内的 `evaluations/diagram_agent_eval.py` 不能未经核验就当成 DiagramAgent 作者的官方 evaluator；其 exact-match/CodeBLEU/RUBY 实现合同要单独审计。不要将本批 9/12 编译率标为官方 Pass@1 或与论文全量结果直接排名。

## 7. 哪些分支不应原样继续

1. 同一小样本上扩大 memory、paired readout、端点头或普通 SFT 的规模。多次收益未稳定，尚无新监督证据支持重开。
2. 弱候选池上的复杂选择器。候选 oracle 尚不够强时，选择不可能弥补生成缺失；oracle 本身也不是部署成绩。
3. 原样的语义 critic/editor 提示或 verbose requirements。曾有大量 no-op、截断和有害编辑；格式成功不足以继续。
4. 固定节点参考补边或把 unmatched endpoint 全当漏节点。已有完整审查显示表示/身份/粒度混淆，不再重复旧标注。
5. 同空间域下的端口穷举、连续 LP、标签占位/画布或选择器扩量。强经典回退已解释现有成功，未证实额外整图收益。
6. 将度量盲区、简单闭式公式、对象事务接口或“agentic evolution”包装成已经有效的新算法。

这些是特定协议下的负结果，不是上述研究方向在数学上不可能有效。重开必须有实质不同的证据/监督/干预，并解释为什么旧负结果不再适用。

## 8. 仅在用户重新授权后：Claude 的第一项交付

先给用户一个简短的去留判断，不立即提交作业：

- 选一个强基线的可重复、描述明确的自然错误，说明当前证据中哪些是模型错误、哪些是描述/参考冲突、哪些是编译/适配问题。
- 查明同样干预是否已试过，并给出普通修复/经典算法能达到的上限。不要再建一套泛用诊断框架。
- 只保留一个有机会胜过强普通控制的假设；明确改变了什么数据、目标或算法。若没有，直说当前不支持继续这条论文主线。
- 下一批若获授权，应固定来源、动作权限、失败分母、同 backbone/同预算控制及停止条件；验证净收益与有害编辑，再谈训练/扩量。不能在已反复曝光的 12/16 来源上宣称泛化。

论文仍缺：可归因的新机制、强同条件对照稳定收益、独立来源确认、关键消融、可信语义评价及质量-成本统计。独立人评没有被 agent 自审替代；测试数不放进效果主表。现在可诚实写方法背景与失败分析，不能写成功摘要或“最优算法”结论。

## 9. 文件保全与安全

2026-12-05 本地抽查 `git ls-files`：`AGENTS.md`、`CLAUDE.md`、`research/CURRENT_RESEARCH_GOAL.md`、`paper/main.tex`、上述综述及 DiagramAgent analysis 脚本均无跟踪记录。`git check-ignore` 确认本批 `research/results/.../analysis/summary.json` 被忽略。不能假设切换电脑/克隆仓库会带走这些文件。

工作区有大量既有修改及删除，本轮不回退、不 commit/push、不打包、不移动权重。若以后要交付仓库，应先制定产物保全/去密钥清单；不得直接 `git add -f research/` 把凭据、缓存和权重一起上传。

Snellius 历史运行环境：`/projects/0/prjs1226/qmeng1/envs/arr1012/bin/python`；本批 scratch 为 `/scratch-shared/qmeng1/primmorph_diagramagent_native12_20261202_v2`。远端可用性本轮未查询。不在登录节点训练，不暴露 Key，不自动恢复旧 API 监控。

本文件与 AGENTS/CLAUDE 顶部暂停说明优先于所有历史 active/queued/next 操作计划。此次交接完成不代表研究目标完成，也不代表重新授权实验。
