# 原文锚定要求评测 + best-of-N：阶段 0（冻结与准备），付费/GPU 执行受阻

日期 2026-12-05。执行者：Claude Code。目标：验证“原文锚定的要求评测 + 按要求满足度做 best-of-N 选择”能否成为 NeurIPS 级贡献。本阶段**没有任何模型生成、API 消费或 GPU 作业**，所以还没有任何效果结论。

## 0. 阻塞（需要用户处理）

| 资源 | 状态 | 证据 | 需要 |
|---|---|---|---|
| OpenRouter API | 不可用 | `.env.openrouter` 的 key 调用 `/api/v1/key` 和 `/credits` 均返回 401 “User not found”；本机没有可用的 DeepSeek key（只有空的 example 模板） | 用户在本机把有效 key 填进 `.env.openrouter`（不要发到聊天），确认账户有余额 |
| Snellius GPU | 不可用 | `ssh snellius` 返回 Connection refused（int6-pub.snellius.surf.nl:22）；尝试其他主机别名被本机自动权限模式拒绝，未绕过 | 用户检查 VPN 或维护状态；如需试其他别名，在本机 Claude Code 权限中放行 |

第 1 项抽取、第 2 项 API 生成器、第 2/3 项 GPU 生成均在此阻塞。下面是不依赖这两者、已完成的部分。

## 1. 已冻结的来源与协议

- 选择脚本：`research/diagnostics/freeze_requirement_eval_sources_20261205.py`，结果在 `research/results/primmorph_requirement_eval_sources_20261205_v1/`。
- 来源：Text2Arch 官方 `newTest.tsv`（7043 行，6760 篇论文）。
- 曝光扫描：复用旧的保守扫描（fresh_spatial_screen.exposure + 12-02 的补充扫描）。修正了一个问题：8 个旧 manifest 的 `excluded_papers` 字段把**全部** newTest 论文写成了排除名单。这是旧选样规则，不代表真实使用过；只剔除这类大于 1000 项的排除字段，其余内容、路径名和文件名照常计入曝光。修正后，真实在本地出现过的 newTest 论文是 38 篇（含 newTest12 全部 12 篇，已核对），manual99 也照样排除。
- 守卫条件：节点数 3–60，且至少有一条有向边，83 行被排除；剩余 6649 篇合格论文。
- 抽样：按难度分层、哈希排序抽 120 篇不同论文：
  - 开发集 40 篇（Easy 21 / Medium 13 / Hard 6）
  - 确认集 80 篇（43 / 26 / 11）
  - 人评包 30 篇取自确认集（16 / 10 / 4）
- 曝光边界：`dot3.tsv` 实际包含几乎全部 newTest 行（7005/7043 的 DOT 完全相同），说明它是全集，不能用它去重来排除训练成员。**Text2Arch checkpoint 的训练成员关系仍无法核实**，结论里不能称“held-out 泛化”。
- 协议：`protocol.json`，加 `protocol_addendum_1.json`（复用已测的 `source_requirements_contract` 抽取 schema；合法的粗粒度、细粒度和路径表示由判分器 J2 处理）。sha256 记录在 `freeze_sha256.txt`。确认集被代码锁住：必须先写 `confirmation_unlocked.json` 才能跑。
- 停止门（已写入协议）：
  - **G0 指标效度**：人评在参考边“可确认性”上 κ≥0.6，且要求满足度（RS）与人评整图忠实度的 Spearman 相关比 Edge F1 高至少 0.10。否则停止整条线。
  - **G1 信息量**：如果各生成器在 Edge F1 和 RS 上的排序 Kendall τ=1，且逐来源 Spearman≥0.9，则 RS 没有新增信息，放弃 benchmark 主张。
  - **G2 方法**：在确认集上，要求满足度选择必须同时赢过 log-prob 选择和不带要求的普通 verifier 选择，配对 bootstrap 95% 区间不含 0，且 Edge F1 比不选择下降不超过 0.02。否则放弃方法主张。
  - **预算**：API 估计超过 100 美元先停；按 token 计数硬性封顶；GPU 上限 10 A100 小时；不训练；不在登录节点计算。
- 防循环：best-of-N 的选择器 J1 用本地 Qwen3-8B，评测器 J2 用另一家族的 API 模型；抽取器和选择器都不读参考 DOT。

## 2. 第 1 项：人评标注包（已完成，待发出）

- 位置：`research/annotations/requirement_eval_human_pack_20261205/`，另有 zip（2.2MB）已通过文件卡发给用户。
- 内容：
  - `README_标注说明.md`：中英文说明，以及怎么发出去、怎么收回。
  - `index.html`：30 个来源的描述和参考图。
  - `sources/Sxx/`：每个来源的 `description.txt` 和 `reference.png`。
  - `partA_reference_edges.csv`：390 条参考边，标注能否从原文确认（Y/N/?）、逐字证据、可接受的替代表示。
  - `partB_requirements.csv`：每个来源 15 个空行，标注者只看文字、独立列出要求。
- 渲染：30/30 参考图成功渲染（官方 DOT 用竖线代替换行，已用现有的 `dot_transport_reader` 解码）。
- 编号与原始 ID 的对照表放在结果目录 `human_pack_key_private.json`，**不随包发出**。
- Part C（判断各模型草稿是否满足要求）等草稿生成后再补发。
- 发放方式：把 zip 发给 2–3 位没参与本项目、懂深度学习架构图的人，各自独立完成；收回的 CSV 放到 `research/annotations/requirement_eval_human_returns_20261205/`。数据来自 Text2Arch 测试集，只能内部标注使用，不要外传。
- **agent 弱审查**：抽取尚未运行，所以还没有可审的抽取结果；本阶段没有任何 agent 标注冒充人评。

## 3. 费用与 GPU 估算（执行前）

按 4 字符≈1 token 估：描述平均 337 token（最大 523），参考 DOT 平均 239 token（最大 760）。

| 环节 | 调用数 | 输入 token | 输出 token |
|---|---:|---:|---:|
| 要求抽取（120 个来源 + 开发集调试 1 轮） | 160 | ≈0.3M | ≈0.25M |
| 2 个 API 生成器 × 120 | 240 | ≈0.24M | ≈0.12M |
| J2 判分：5 个生成器草稿 600 份 + best-of-N 全部 960 个样本 | 1560 | ≈3.9M | ≈1.25M |
| 合计 | ≈1960 | ≈4.5M | ≈1.6M |

| 单价假设（美元/百万 token，输入/输出） | 估计总费用 |
|---|---:|
| 小型强模型 0.5 / 2 | ≈6 美元 |
| 前沿模型 3 / 15 | ≈38 美元 |
| 最贵档 5 / 25 | ≈63 美元 |

- 三档都低于 100 美元。建议硬上限 60 美元，由 `spend_ledger.jsonl` 累计、超限即停。
- 实际单价必须在运行时从 OpenRouter 价格页核对并写入台账。我目前无法确认当下可用模型的确切 ID 和价格。
- dry-run 实测：开发集抽取（前沿价）约 1.2 美元。

GPU（A100）：
- 3 个本地生成器各 120 份，约 1.5 小时。
- Qwen3-8B 的 best-of-N（N=8，960 个样本），约 1.5 小时。
- J1 本地判分与普通 verifier 判分，约 1.5 小时。
- 合计约 5 小时，上限 10 小时。

## 4. 已写好、待解锁即可运行的代码

- `research/diagnostics/requirement_eval_api_20261205.py`：抽取阶段已实现。复用 `source_requirements_contract` 的 prompt 和严格解析器，以及 `openrouter_client`；有每次调用台账、美元上限、失败保留和确认集锁；dry-run 已验证。生成和判分阶段的 prompt 已定义，代码尚未实现。
- 第 2/3 项 GPU 部分计划复用现有的 `official_fresh_draft_runner.py`（Text2Arch checkpoint）、12-02 的 Qwen native runner 和 `diagramagent_native_runner_v2.py`，并按本协议新冻结一版；这部分尚未编写。

## 5. 下一步（按顺序）

1. 用户恢复 API key 和 Snellius → 我先 dry-run 并报告精确费用 → 在开发集 40 个来源上跑抽取 → 我做 agent 弱审查（标明不是人评）→ 冻结 prompt。
2. 发出人评包（用户操作）。
3. 生成：5 个生成器在 120 个来源上各生成 1 份草稿，Qwen3-8B 再生成 8 个样本 → J1/J2 判分 → 解锁确认集，只评一次。
4. 按 G0/G1/G2 写结论。任何一个门不过就如实写负结果。

## 6. 本阶段改动

- 新增脚本：`freeze_requirement_eval_sources_20261205.py`、`build_requirement_human_pack_20261205.py`、`requirement_eval_api_20261205.py`。
- 新增目录：`research/results/primmorph_requirement_eval_sources_20261205_v1/`、`research/annotations/requirement_eval_human_pack_20261205/`，以及 `research/annotations/requirement_eval_human_pack_20261205.zip`。
- 没改旧结果；0 API 消费、0 GPU、不 push；key 从未打印。
