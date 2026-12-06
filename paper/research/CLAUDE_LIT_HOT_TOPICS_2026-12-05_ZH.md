# 文献与定位调研：2026 顶会热点 × 文本到技术图生成 × 等价感知结构 RL（2026-12-05）

范围：只做网络检索与文献阅读（WebSearch/WebFetch），未跑实验、未用 GPU/付费 API。
标注约定：**[已核]**=本轮打开过官方页/arXiv/ACL Anthology 页面；**[摘要级]**=仅检索结果摘要或二手汇总；**[未核]**=凭既有知识、本轮未打开原始页。
所有数字以来源原文为准；第三方统计（Paper Copilot、个人博客）不等于官方数字。

---

## 1. NeurIPS / ICLR / ICML 2026 热点

### 1.1 录用统计

| 会议 | 提交 | 录用 | 录用率 | 来源 / 可信度 |
|---|---|---|---|---|
| ICLR 2026 | 19,525 有效提交（另有 779 desk reject、5,042 撤稿；13,763 得到决定） | 5,355 | 27.4% | 官方博客 [A Retrospective on the ICLR 2026 Review Process](https://blog.iclr.cc/2026/03/31/a-retrospective-on-the-ICLR-2026-review-process/) **[已核]**。Paper Copilot 给出 19,814 / 5,350（224 oral），口径不同 |
| ICML 2026 | 23,918 | 6,352 | 26.6%（spotlight 536，2.2%） | [RIKEN AIP](https://aip.riken.jp/news/icml2026/)、WASP 新闻 **[摘要级]**；Wikipedia/Paper Copilot 另报 24,371 提交，未调和 |
| NeurIPS 2026 主会 | 30,709 有效提交 | 约 7,900（页面带星号） | 25.7% | [RIKEN AIP](https://aip.riken.jp/news/neurips2026/) 标注引用 neurips.cc **[已核 RIKEN 页]**；未找到官方 PC 博客 |
| NeurIPS 2026 workshop | 454 有效提案 | 102 | 约 22.5% | [NeurIPS 博客](https://blog.neurips.cc/2026/08/10/announcing-the-neurips-2026-workshops/) **[摘要级]** |

### 1.2 主题热度（有数字的来源）

| 指标 | 数字 | 来源 |
|---|---|---|
| ICLR 2026 作者关键词（原始字符串，未合并大小写） | "Large Language Models" 1,055；"Reinforcement Learning" 798；"LLM" 727；"Large Language Model" 457；"reinforcement learning" 404；"large language models" 382；"Benchmark" 337；"LLMs" 329。合并后 LLM 类约 2,900、RL 类约 1,200（本文自行相加） | [Paper Copilot ICLR 2026](https://papercopilot.com/venue-overview/iclr-2026-venue-overview/) **[已核]**，第三方 |
| NeurIPS 2026 嵌入聚类（9,110 篇，Qwen3-Embedding 聚 150 类） | LLM agents 占比 2.9%→6.8%（约 620 篇），是唯一涨幅 >2pp 的方向；增长最快前 10 中 6 个与 agent 有关（测试、可靠性、记忆、安全、编码、多智能体），agent memory 7→66 篇；GNN 2.5%→1.4%；标题/摘要含 "benchmark" 32%→38% | [What 9,110 NeurIPS 2026 papers are about](https://mohammadi.cv/neurips/2026/) **[已核]**，个人分析，约 1,900 篇当时无展示形式 |
| RLVR 在 NeurIPS 中占比 | 2020–21 为 0；2025/2026 分别约 1.5%/1.1% | Zenodo "Illustrated NeurIPS" 数据集 **[摘要级]** |
| RLVR 论文量 | awesome-RLVR 列表称"新增 ICLR 2026 + ICML 2026 共 135 篇" | [opendilab/awesome-RLVR](https://github.com/opendilab/awesome-RLVR) **[摘要级]** |
| ICML 2026 获奖 | Outstanding Paper Honorable Mention 含 RLVR 主题论文（The Obfuscation Atlas…RLVR with Deception Probes） | ICML 博客 **[摘要级]** |
| ICLR 2026 获奖 | Outstanding：Transformers are Inherently Succinct；LLMs Get Lost in Multi-Turn Conversation；HM：Polar Express（Muon） | [ICLR 博客](https://blog.iclr.cc/2026/04/23/announcing-the-iclr-2026-outstanding-papers/) **[摘要级]** |

**结论（定性，基于以上）**：LLM + RL 后训练（RLVR/GRPO、奖励设计、rubric/judge 奖励）、agent（尤其记忆/可靠性/多智能体）、benchmark 是 2026 三大会最显著热点；GNN 相对下降。官方按 primary area 的分布本轮**未找到**（ICLR fact sheet PDF 无法解析，[未核]）。扩散、test-time scaling 本轮**无可引用的计数**。

### 1.3 "递归自我改进（RSI）"是否热点

- **是 ICLR 2026 的正式 workshop**：[ICLR 2026 Workshop on AI with Recursive Self-Improvement](https://iclr.cc/virtual/2026/workshop/10000796)，[官网](https://recursive-workshop.github.io/) **[已核]**。组织者含 Mingchen Zhuge、Sherry Yang、Jürgen Schmidhuber 等；非存档；投稿截止 2026-02-10。
- **规模**：[录用页](https://recursive-workshop.github.io/papers.html) **[已核]** 110 篇（4 oral、21 spotlight、75 poster、10 short）。
- **含义**：官网不给形式定义，把 RSI 描述为系统"诊断自身失败、批评自身行为、更新内部表示、修改外部工具"的工程问题；六个视角：改什么（参数/世界模型/记忆/工具/架构）、何时改（episode 内/测试时/部署后）、怎么改（奖励/模仿/进化搜索）、在哪（web、游戏、机器人、科学）、安全、评测。即**实用型自我改进循环**（self-play、自生成数据、自演化 agent、test-time self-improvement），不是奇点式理论。
- **代表论文**：Oral 有 Agent0（工具集成自演化 agent）、PostTrainBench（agent 能否自动化后训练）等；spotlight 有 Language Self-Play、Self-Evolving Rubrics、Anchored Self-Play for Code Repair、GASP；poster 有 *Reward Hacking in Self-Improving Code Agents*。**没有图表/diagram 生成论文**，最近的是 chart-to-code 迭代精炼。
- **NeurIPS 2026**：本轮未检索到同名 RSI workshop（不等于不存在，[未核]）。
- 相关主会工作：Absolute Zero（[NeurIPS 2025](https://arxiv.org/abs/2505.03335)）、R-Zero（NeurIPS 2025）**[摘要级]**。

**对本项目的意义**：RSI 是热词，但它的主线是"agent/self-play 循环"。我们的核心是奖励的等价设计，硬套 RSI 叙事会显得牵强。比较稳妥的做法是：只在"把奖励器当 verifier 做自生成数据或 self-play"时引用这条线。

---

## 2. 同任务论文（2024–2026）

| 论文 | 会议 | 输出/IR | 方法 | 奖励/训练信号 | 评测 | 已知问题（作者自述或已核） |
|---|---|---|---|---|---|---|
| AutomaTikZ | ICLR 2024 [poster](https://www.iclr.cc/virtual/2024/poster/17553) **[摘要级]** | TikZ | 文本→TikZ SFT（DaTikZ） | SFT | 图像/代码相似度、人评 | TikZero 指出只能用带 caption 的程序训练 |
| DeTikZify | NeurIPS 2024 [poster](https://nips.cc/virtual/2024/poster/94474) **[摘要级]** | TikZ | 图/草图→TikZ，MCTS 推理时精炼 | SFT + MCTS（视觉相似度） | 图像相似度 | 无文本引导（TikZero 语） |
| TikZero | ICCV 2025 [arXiv 2503.11509](https://arxiv.org/abs/2503.11509) **[摘要级]** | TikZ | 以图像表征为桥，解耦文本理解与程序生成 | SFT | 同上 | — |
| DiagrammerGPT | COLM 2024 [arXiv 2310.12128](https://arxiv.org/abs/2310.12128) **[摘要级]** | 布局计划→扩散渲染 | LLM 规划 + 审稿式修正 + 扩散 | 无 RL | CIDEr、CLIP 等 | 像素输出不可编辑 |
| StarVector | CVPR 2025 [arXiv 2312.11556](https://arxiv.org/abs/2312.11556) **[摘要级]** | SVG | 图像编码器 + StarCoder | SFT（SVG-Stack 2M） | DinoScore 等 | 作者称像素指标不可靠 |
| RLRF | NeurIPS 2025 [arXiv 2505.20793](https://arxiv.org/abs/2505.20793) **[摘要级]** | SVG | 渲染后与 GT 图比对做奖励 | GRPO 类 RL，渲染相似度奖励 | 图像相似 | 依赖参考图像；奖励只看外观 |
| DiagramAgent / DiagramGenBenchmark | CVPR 2025 [arXiv 2411.11916](https://arxiv.org/abs/2411.11916)（项目既有核查） | 多种代码 | plan/code/check 多 agent | 无 RL | 代码指标 + 视觉 | 检查器是否找到真错误未报告 |
| DiagramEval | EMNLP 2025 [Anthology](https://aclanthology.org/2025.emnlp-main.640) **[摘要级]** | — | 把图当图（节点=文本、边=连接），节点对齐 + 路径对齐 | 评测 | — | 评测而非训练；"路径对齐"思想与我们"边 vs 多跳路径"等价**相近** |
| Text2Arch | ICLR 2026 [arXiv 2604.14941](https://arxiv.org/abs/2604.14941) **[已核摘要/项目既有]** | DOT→Graphviz | 75k 描述-DOT 数据，7–8B SFT | SFT | Node/Edge F1 等 | 项目已发现：官方 Edge F1 对边顺序敏感；参考边多涉及未匹配端点 |
| AutoFigure | ICLR 2026 [arXiv 2602.03828](https://arxiv.org/abs/2602.03828) **[摘要级]** | 结构化布局→渲染 | 长文（>10k token）→语义解析/布局规划→美学渲染，erase-and-correct | 无 RL | FigureBench 3,300 对；人评 66.7% 达发表标准 | 侧重美观，结构保真非重点 |
| SciFlow-Bench | ACL 2026 [Anthology](https://aclanthology.org/2026.acl-long.807/) **[摘要级]** | 任意图像 | 把最终图像逆解析成图，与 GT 图比较 | 评测 | 结构可恢复性 + 感知指标 | 作者称复杂拓扑仍难；逆解析器本身有误差 |
| OmniDiagram (VIVA) | ACL 2026 Findings [arXiv 2604.05514](https://arxiv.org/abs/2604.05514) **[摘要级]** | LaTeX/Mermaid/PlantUML | SFT + GRPO；离线生成针对性视觉问题，VLM 回答 | VIVA QA 奖励 + 格式奖励；渲染失败为 0 | M3²Diagram 196k；多基准 SOTA | 依赖问题生成器/VLM 判断，QA 只覆盖抽到的问题 |
| VISTA | EMNLP 2026 main [Anthology](https://aclanthology.org/2026.emnlp-main.2403/) **[已核]** | 语义 IR→确定性布局→可编辑 | 免训练：LLM 抽语义，确定性算法算几何，VLM 联合看 PNG+源码局部修 | 无训练 | 150 prompt，8 个基线成对可读性比较 | 可读性是组内相对分；无学习 |
| GeoSVG-RL | arXiv 2605.25447（2026-05，预印本）**[摘要级]** | 布局计划→SVG | Qwen2.5-Coder-7B，SFT 暖启动 + GRPO | 可执行 + 几何奖励（锚点、文本包含、边距、Edge Connectivity F1）+ 课程 | 自建 | 作者自述依赖合成数据，复杂布局易全局溢出 |
| UML→PlantUML formalism-aware reward | MODELS 2026 [arXiv 2607.28987](https://arxiv.org/abs/2607.28987) **[已核摘要]** | PlantUML | VLM SFT + GRPO | 从可分析模型（XMI、控制流图）得出的结构奖励 | 编译率 + 转换质量 | 作者称 RL 阶段收益在 held-out 上"仍待确认"；未说明如何处理等价表示 |
| SVGFaith | arXiv 2611.06048（预印本）**[已核摘要]** | — | 忠实度指标的元评测；把 prompt 拆成需求依赖图 + VQA | 评测 | 1,842 对照对 + 1,327 人评 | CLIP 类指标在空间关系/属性绑定上 ≤0.672（随机 0.5） |
| Flowchart2Mermaid | arXiv 2512.02170 **[摘要级]** | Mermaid | 图像→Mermaid | 非 RL | 结构准确度 | 指出仅靠嵌入相似度识别不出缺失和结构错误 |

**同任务现状**：
- 文本→结构图的 RL 已出现三条路线：VIVA（视觉 QA）、GeoSVG-RL（几何 + Edge Connectivity F1）、UML 的模型结构奖励。
- **没有找到**一篇的奖励显式建模"合法表示差异"，即粒度合并/拆分、直接边与多跳路径、别名。
- 最接近的思想出现在评测端，不在训练奖励里：DiagramEval 的路径对齐、SciFlow 的逆解析。

---

## 3. 可借鉴的方法

| 方向 | 代表工作 | 机制 | 对我们的启示 |
|---|---|---|---|
| 图匹配做奖励（最早先例） | Rewarding Smatch, ACL 2019 [P19-1451](https://aclanthology.org/P19-1451/) **[摘要级]** | AMR 句级 Smatch（变量对齐下的三元组 F1）做 self-critical 策略梯度奖励 | **必须引用的直接祖先**："对齐不变的图匹配奖励"不新，新意只能在等价关系本身 |
| 结构不变性奖励 | GRAIN, Findings EMNLP 2026 [Anthology](https://aclanthology.org/2026.findings-emnlp.1531/) **[已核摘要]** | 抽取的中间图与 GT 拓扑比对（对节点改名/叙述改写不变） | 最近的"不变性奖励"邻居；但它的不变性是改名/改写，不含粒度和路径等价 |
| KG 构建 RL | AutoGraph-R1, ACL 2026 [arXiv 2510.15339](https://arxiv.org/abs/2510.15339)；GRAPH-GRPO-LEX [arXiv 2511.06618](https://arxiv.org/abs/2511.06618) **[摘要级]** | GRPO；奖励来自下游 QA 效用或图指标 | 可用"下游效用"作额外对照奖励 |
| 图生成 RL | Graph-GRPO, ICML 2026 [poster](https://icml.cc/virtual/2026/poster/65744) **[摘要级]** | 图流模型 + 可验证奖励（分子） | 领域不同；说明"图 + GRPO"本身不新 |
| SQL：部分奖励与过度设计 | Reasoning-SQL, COLM 2025 [arXiv 2503.23157](https://arxiv.org/abs/2503.23157)；Arctic-Text2SQL-R1 [arXiv 2505.20315](https://arxiv.org/abs/2505.20315) **[摘要级]** | 前者用组合部分奖励（schema linking、n-gram、judge）；后者认为复杂部分奖励易被 hack，只用"执行等价 + 可执行"的极简奖励 | 我们的 quotient 奖励必须证明"更宽容但不更易 hack" |
| SQL 语义等价评测 | Test-suite accuracy（Zhong et al., EMNLP 2020，arXiv 2010.02840）**[未核]** | 用蒸馏测试库判断查询语义等价 | 类比"执行等价"：我们的"源文本可确认"相当于一个测试库 |
| 代码等价/语义奖励 | OORL/GEPO [arXiv 2505.12723](https://arxiv.org/abs/2505.12723)；CodeRL+ [arXiv 2510.18471](https://arxiv.org/abs/2510.18471) **[摘要级]** | 等价中间表示组的偏好；执行轨迹对齐 | "等价类内不惩罚"的代码侧先例 |
| Rubric/judge 奖励 | Rubrics as Rewards, ICLR 2026 [arXiv 2507.17746](https://arxiv.org/abs/2507.17746)；Self-Evolving Rubrics（RSI workshop spotlight）**[摘要级]** | 清单式 rubric 交给 judge 打分，用 GRPO 训练 | **强基线**：审稿人会问"为何不直接用 LLM-judge rubric" |
| 奖励信号可疑性 | Spurious Rewards, ICML 2026 [PMLR v306](https://proceedings.mlr.press/v306/shao26d.html) **[摘要级]** | Qwen 系列上随机/错误奖励也能涨分（GRPO clip 偏差），换模型家族不成立 | **必须加随机奖励对照，并换非 Qwen 模型** |
| Self-play / 自演化 | Absolute Zero（NeurIPS 2025）、R-Zero（NeurIPS 2025）、Agent0、Language Self-Play（RSI workshop）**[摘要级]** | 自提任务、自解题、执行器验证 | 可选扩展：奖励器当 verifier，自生成"等价改写"做数据增广；非主线 |
| 多轮自纠 | SCoRe, ICLR 2025（项目既有核查） | 第二轮奖励"纠正进展"并惩罚改坏 | 若做编辑式 RL 可借鉴 |
| 评测元分析 | SVGFaith（预印本）；Reward Hacking in Self-Improving Code Agents（RSI poster）**[摘要级]** | 指标在结构维度上失效；自改进中的奖励 hack | 支撑"指标/奖励错配"这一动机 |

---

## 4. 诚实评估

### 4.1 新颖性
- **不新的部分**：
  - DOT/语义 IR + 经典布局引擎：Text2Arch、VISTA、AutoFigure 已有。
  - 对结构图做 GRPO：OmniDiagram/VIVA、GeoSVG-RL、UML 2607.28987 已有。
  - 图匹配做奖励：Rewarding Smatch 2019 已有。
  - 不变性奖励：GRAIN 2026 已有。
  - 部分/等价奖励：SQL、代码方向均有先例。
- **可能新的部分（检索范围内未见先例）**：一个**以源文本片段锚定的商图（quotient）等价关系**，把三类合法表示差异显式划入等价类：
  - 粒度（合并/拆分）；
  - 原文不要求直接连接时，直接边与多跳路径等价；
  - 原文逐字锚定的别名。
  
  同时只惩罚原文可确认的错误：缺失、反向、错连、幻觉实体。另一个可能的贡献是经验证据：参考图匹配奖励（Edge F1）会惩罚合法差异，把策略推向参考数据集的风格。
- **定位强度**：属于"奖励设计 / 评测–训练错配"贡献，而非新架构或新任务。新颖性中等，取决于两点：(a) 等价关系能否被可靠、廉价地计算；(b) 能否证明它在独立评测上带来收益，而不只是在自己的指标上涨分。

### 4.2 最接近的先例（审稿人会点名）
Rewarding Smatch（图匹配奖励）、GRAIN（结构不变性奖励）、OmniDiagram/VIVA（同任务 RL 奖励）、GeoSVG-RL（同任务 Edge F1 型奖励）、DiagramEval（路径对齐评测）、SciFlow-Bench（结构可恢复评测）、Rubrics as Rewards（judge 型奖励替代方案）、Arctic-Text2SQL-R1（"复杂奖励易被 hack"的反论）。

### 4.3 审稿人可能的问题
1. **等价判定可靠性**：商图与"原文是否要求直接连接"由谁判定？与人工标注一致性如何（κ）？锚定失败或改写同义时怎么处理？
2. **可 hack 性**：宽容奖励会不会鼓励"全合并成粗节点"或"用长路径凑连通"？需要过度合并和多余路径的惩罚，并给出构造性攻击测试。项目 Task A 已显示 lenient 与 strict 分数分叉（T2A .81 vs Qwen .94），恰好说明宽容口径可能偏向某个生成器。
3. **独立评测**：收益是否在非自家指标上成立？包括 SciFlow 逆解析、官方 Edge F1、人工盲评。需要同时报告"没有退步"。
4. **强对照**：Edge F1、嵌入相似、VIVA QA、LLM-judge rubric（RaR）、随机奖励（Spurious Rewards），全部同预算、同 Qwen3-8B。还需至少 1 个非 Qwen 模型，排除 Qwen 特异的 GRPO 现象。
5. **泛化**：是否只对 Text2Arch 风格有效？跨数据集（DiagramGenBenchmark、SciFlow）和跨图族（流程图/UML）的情况。
6. **数据与泄漏**：Text2Arch 训练集与评测来源的重叠；"本地新来源"不能称为官方 held-out。
7. **计算与可复现**：奖励计算成本（图匹配是否需要 MILP/LLM 锚定）、每步时延。

### 4.4 投稿去向
- **ACL / EMNLP 主会（ARR）**：最匹配。同任务主要近邻都在 ACL 系（SciFlow、OmniDiagram、VISTA、DiagramEval、GRAIN）。"文本锚定的等价奖励"是 NLP 语义问题。
- **NeurIPS / ICLR 主会**：需要把贡献提升为通用的"等价感知可验证奖励"框架。至少两个领域（如结构图 + KG/AMR 抽取，或 + Text-to-SQL），并给出形式化（商集上的奖励、hack 上界或一致性分析）。仅凭单一图表任务风险较高。
- **Workshop**：若只有单数据集、单模型族的初步结果，适合 RLVR/奖励设计类或自我改进类 workshop。ICLR 2026 RSI workshop 已结束，2027 年各 workshop 本轮未核。
- 前置条件（与项目 CLAUDE.md 一致）：目前没有任何 GRPO 结果。在此之前不宜声明新颖性或 SOTA。

---

## 5. 本轮限制
- 未打开 NeurIPS 2026 官方 PC 博客，ICLR fact sheet PDF 也无法解析。官方 primary-area 分布空缺。
- 多数论文只读了摘要或检索摘要，未通读方法与附录。GeoSVG-RL、SVGFaith 等为预印本。
- Test-suite accuracy（Zhong 2020）本轮未打开原文，标 [未核]。
- 未检索 OpenReview 评审意见。
