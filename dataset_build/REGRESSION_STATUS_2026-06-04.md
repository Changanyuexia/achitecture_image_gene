# Diagram Regression Status

日期：2026-06-04

## 总结

本轮按大类重新整理并回归，区分“已有实现并已压测”和“规划中/未完整实现”。

已经完成本轮回归的大类：

- 架构图
- 流程图
- 架构流程图
- UML 时序图
- 接口通信拓扑
- 时间图 / 甘特图

尚未完整实现的大类：

- 结构图：ER 图、类图、数据结构图。
- 树/层级图家族：组织架构、WBS 等。注意：`树型组成结构图` 目前属于架构图模板中的一种，不等价于完整 hierarchy/tree renderer。

## 本轮回归结果

| 大类 | 覆盖图类型 | 数量 | 结果 |
|---|---:|---:|---|
| 架构图 | 总体架构、功能架构、技术架构、数据架构、树型组成结构 | 17 | Qwen -> JSON -> draw.io XML -> SVG/PNG 全部 passed |
| 架构图 XML quality | 上述 17 个图的双 XML 输出 | 34 | 0 errors，6 warnings |
| 架构流程图 | DFD、跨职能泳道、compound | 30 | 0 errors / 0 warnings / 0 severe |
| 接口通信拓扑 | 内部接口 topology mock | 100 | 0 failing |
| 物理部署 | physical deployment mock | 3 | 0 errors / 0 warnings |
| 流程图 | 系统功能逻辑、算法流程、状态转移、页面流转 | 10 | 0 failing |
| UML 时序图 | participant/lifeline/message mock | 10 | 0 failing |
| 甘特图 | time/gantt mock | 10 | 0 failing |

## 新增回归脚本

- `dataset_build/flowchart/scripts/run_flowchart_mock_stress.py`
- `dataset_build/time/scripts/run_gantt_mock_stress.py`
- `dataset_build/architecture flowchart/scripts/run_sequence_mock_stress.py`

这些脚本生成通用 mock IR，并跑确定性渲染，不依赖具体业务节点文本。

## 关键产物

- 架构图批量结果：`dataset_build/architecture/outputs/safety_check/summary.json`
- 架构图 XML 质量检查：`dataset_build/architecture/outputs/safety_check/render_quality_summary.json`
- 架构流程图结果：`dataset_build/architecture flowchart/outputs/safety_check/summary.json`
- 接口拓扑结果：`dataset_build/architecture flowchart/outputs/safety_check/internal_interface_mock_stress/summary.json`
- 流程图 mock 结果：`dataset_build/flowchart/outputs/safety_check/mock_stress/summary.json`
- UML 时序 mock 结果：`dataset_build/uml sequence/outputs/safety_check/mock_stress/summary.json`
- 甘特 mock 结果：`dataset_build/time/outputs/safety_check/mock_stress/summary.json`

## 人工检查结论

已人工查看代表性高风险图：

- 架构流程图 contact sheet：DFD、泳道、compound。
- 接口拓扑 100 mock contact sheet。
- 物理部署 contact sheet。
- 流程图：算法回路、多反馈回路。
- UML 时序图：多 participant、多返回消息。
- 甘特图：长任务名、依赖线、里程碑。
- 架构图：高层数总体架构、十五层技术架构、树型组成结构。

没有发现阻断级问题：

- 文字压框；
- 节点出界；
- 明显重复裸线；
- 箭头缺失；
- 虚线/实线重叠；
- 边框压线；
- 主体内容不可读。

## 非阻断观察项

- 架构图高层数压力样例会变成长图，XML quality 报 `unusual_aspect_ratio`。这不是渲染错误，但说明后续可以增加分页/分栏策略。
- UML 时序图中跨多个 participant 的长返回消息可读，但视觉上偏重。后续可以加入返回消息分组或局部压缩策略。
- Graphviz 流程图的 edge label 能渲染，但对少数回路线标签的审美避让仍不如自研 SVG renderer。

## 是否需要 6 轮

建议采用“最多 6 轮，满足条件提前停止”的机制：

1. 每轮跑 deterministic mock stress。
2. 每轮生成 summary 和 contact sheet。
3. 人工检查发现阻断问题则修通用规则，进入下一轮。
4. 连续 2 轮自动检查通过且人工无阻断问题，可以提前停止。

本轮不是完整 6 轮。原因是当前新增 mock stress 和既有 stress 均未发现阻断问题；Qwen 全量抽取链路耗时较长，不适合作为每轮全量回归。推荐后续把 Qwen 抽取层和 renderer 层拆开：

- renderer 层：可以高频 6 轮 mock stress。
- Qwen 抽取层：按每类图抽样跑，重点看 JSON schema、grounding 和漏抽/错抽。

## 未完成事项

- UML 时序图 renderer 目前仍复用 `architecture flowchart` renderer 中的 sequence 分支，应拆到 `dataset_build/uml sequence/scripts`。
- 外部接口 topology 尚未像内部接口一样做 100 mock stress。
- 结构图家族未实现：ER、类图、数据结构图。
- 树/层级图家族未实现：组织架构、WBS。当前 `树型组成结构图` 只是架构图类别中的模板样例。
