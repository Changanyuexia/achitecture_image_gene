# 计划更新（2026-12-06 10:40，按用户和协调会话的最新要求）

- **目标会议**：改投 ACL 2027。ARR 截稿 2027-01-04，所以 12 月底前要出全部主结果。看完审稿分数后，再考虑转投 NeurIPS 或 ICML。
- **数据集**：只保留 2 到 3 个。
  - Text2Arch：主数据集。
  - DiagramGenBenchmark：只用 DOT 图类子集。
  - M³²Bench：只用 Mermaid 子集，有余力再做。
  - VGBench：不做。
- **方法名**：暂定 RSI-Diagram，最终名字待用户确认。协调会话提过的候选名是 IsoMorph，它强调三点：用图同构匹配做可验证奖励、学会领域的表示约定、补上选择缺口。用户指出"协同进化"类工作太多，所以命名和卖点都要更有区分度。
- **核心卖点**：在技术图上做多轮自训练，突出数据效率。也就是只用模型自己生成的少量数据，就能追上或超过全量参考监督。
- **必备对照**：用参考 DOT 直接做 SFT，分 3 个规模：
  - 208 条随机来源；
  - 879 条，和第 2 轮保留的来源完全相同；
  - 2000 条全部来源。

  三个对照和自训练用同样的超参数、同样的评测协议。

---

# PrimMorph-RSI 实验计划（2026-12-06）

来源：协调会话转来的计划要点，按原文逐条写入。项目文件夹里的完整版本 research/RSI_EXPERIMENT_PLAN_2026-12-06_ZH.md 本机尚未拉取。

## 目标会议

- 主投：NeurIPS 2027 主会。
- 备选：ICLR 2028 或 ACL ARR 2027。

## 1. 方法 CoRSI

由三部分组成，外加一套防 hacking 措施。

- **G：生成器自改进。**
  - 先做 ReST-EM SFT，然后做 DPO 或 GRPO。
  - 奖励是对训练集参考计算的 Edge F1，加上格式奖励。
- **V：验证器协同进化。**
  - 每一轮用当前生成器 G_t 的样本和参考标签，重新训练 Jev 式校准验证器。
  - 目的是补上自训练后 log-prob 过度自信造成的选择缺口。第 1 轮的情况是：log-prob 挑出来的结果 0.309，比随机挑的 0.316 还低，而 oracle 是 0.437。
- **P：策略种群进化。**
  - 做法参照 GEPA 和 DGM：用反思来变异 prompt 策略，按每个来源的 Pareto 前沿决定保留哪些。
  - 目的是扩大候选的多样性。已有证据：两种 prompt 的候选合并后，oracle 从 0.383 升到 0.464。
- **防 hacking。**
  - 适应度只用训练集参考来算。
  - 加上与原文锚定的硬检查。
  - 评测独立进行，跑 3 个种子。

## 2. 数据集

| 数据集 | 规模 | 指标 |
|---|---|---|
| Text2Arch | 训练 6 万；开发 40；确认 80；全量 7,043 条，另有 99 条人工标注 | Node F1、Edge F1 |
| DiagramGenBenchmark | 训练 6,713；测试 270，其中图类约 170 | Pass@1、ROUGE-L、CodeBLEU，加图 F1 |
| M³²Bench Text-to-Code | Mermaid 168、PlantUML 188、LaTeX 141 | 执行率、视觉分，加图 F1 |
| VGBench Graphviz | 1,843，用于零样本迁移 | CLIP、FID，加图 F1 |

所有数据集都另外报告布局 strict 通过率，并做一个人评子集。

## 3. Baseline

- Text2Arch 官方 checkpoint 的 greedy 和 best-of-8。
- Qwen3-8B 原始模型。
- 在 Text2Arch 全量训练集上做 SFT，作为强监督控制。
- STaR 和 ReST-EM。
- GeoSVG-RL、VIVA、Visual-ERM、Sketch2TikZ 式的 RL，用同一个 backbone 复现。
- DiagramAgent。
- GPT-5.6 和 Gemini。

## 4. 成本统计

- 每一轮分别记录：
  - 采样、打标签、训练、评测各自用掉的 A100 小时；
  - token 数；
  - API 费用；
  - 墙钟时间；
  - 数据条数。
- 画出效果随成本变化的曲线。
- 每轮自动写入 cost_ledger.json。

## 5. 消融

- 去掉 V。
- 去掉 P。
- 去掉防 hacking。
- 轮数取 1 到 4。
- 每题采样数 N 取 4、8、16。
- 数据量取 0.8k、2k、5k。
- 模型规模取 Qwen3-4B、8B、14B。
- 每个设置跑 3 个种子。

## 6. 停止门

- 第 2 轮 greedy 必须显著超过 Text2Arch greedy。
- V 必须在至少两轮里显著超过 log-prob。
- P 必须让 oracle 和挑选后的结果都显著提高。
- 确认集和全量测试各只评一次。

## 7. 时间线

| 月份 | 内容 |
|---|---|
| 12 月 | 在 Text2Arch sample 上完成主线，加入 V、P 和强监督 SFT |
| 1 月 | 扩展到四个数据集的 sample，复现 RL baseline |
| 2 月 | 跑全量实验和 3 个种子 |
| 3 月 | 做消融、成本统计和人评 |
| 4 月 | 写论文 |
| 5 月 | 投稿 |
