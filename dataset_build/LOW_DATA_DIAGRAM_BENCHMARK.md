# Low-Data Diagram Generation Benchmark 方案说明

## 1. 当前项目在做什么

这个项目不是单纯的“画图工具”，而是在做一个低数据条件下的文档到可编辑图表生成与评估框架。

整体链路是：

```text
原始文档 / Markdown / DOCX
  -> LLM/Qwen 抽取结构化 IR/JSON
  -> IR 校验与规范化
  -> 按图类型调用渲染器
  -> 生成 SVG/XML/PNG
  -> SVG/XML 几何校验
  -> 人工截图检查
  -> 反向修正规则与 mock 压测
```

这个工作关注的问题是：在真实样本很少的情况下，如何让图表生成系统可评估、可迭代、可证明稳定。

## 2. 已覆盖的图类型

目前项目按大类组织图表生成能力。

### 2.1 流程图家族

包括：

- 系统功能逻辑流程图
- 算法流程图
- 状态转移图
- 页面流转交互图

技术路线：

```text
typed_graph_ir -> validator -> Graphviz DOT -> SVG/PNG
```

流程图更适合用 Graphviz 这类成熟布局引擎，因为核心问题主要是节点、边、分支、回路和层级方向。

### 2.2 架构图家族

包括：

- 分层架构图
- 模块架构图
- 部署相关架构图
- 黑白拓扑类架构图

这类图重点是结构分区、层次关系、模块归属、组件边界。

### 2.3 架构流程图家族

包括：

- DFD 数据流程图
- 跨职能泳道图
- compound/module 分组图

这类图不能直接套普通 Graphviz，因为它同时包含：

- 模块分区
- 泳道
- compound group
- 底部资源模块
- 跨模块虚线
- 模块内实线流程
- 端口分配
- 正交路由
- 几何避障

因此当前使用独立的 architecture flowchart renderer，并吸收空间原语中的端口、通道、LaneGraph、几何校验思想。

### 2.4 UML 时序图

时序图已经单独拆出，不再混到泳道图里。

核心规则：

- participant header
- lifeline
- 水平消息箭头
- 返回消息虚线
- 时间自上而下推进

### 2.5 接口通信拓扑

内部/外部接口拓扑图不硬套彩色架构流程图模板，而是走独立黑白 topology profile。

这类图强调：

- 外部环境
- 系统边界
- 内部模块
- 接口方向
- 资源/管理模块汇聚

## 3. Low-Data Benchmark 的问题

低数据场景下，真实图数量有限，不能依赖大规模标注图训练和评估。

主要挑战包括：

- 真实图少，覆盖不了复杂布局问题。
- LLM/Qwen 抽取 JSON 会出现重复边、反向边、漏边、错分组。
- 即使语义 JSON 基本正确，渲染也可能出现重叠、压线、文字被穿过、箭头方向混乱。
- 自动指标容易漏掉人眼明显觉得不舒服的问题。
- 不同图类型不能完全共用同一套布局规则。

因此 benchmark 不能只评估文本到 JSON 是否正确，还要评估 JSON 到 SVG/PNG 是否几何稳定、视觉可读。

## 4. Benchmark 三层设计

### 4.1 第一层：真实样本 Benchmark

真实样本来自军用 DOCX、原始 Markdown、人工整理的参考图。

每个真实样本尽量保留：

```text
原始文本 / Markdown
参考图片
LLM/Qwen 抽取 JSON
manual JSON / gold JSON
渲染 SVG/XML
渲染 PNG
人工问题记录
```

这一层样本数量少，但质量最高，用来定义真实目标。

典型真实样本包括：

- 数据流程图 DFD
- 跨职能泳道图
- compound 模块分组图
- 模块交互时序图
- 内部接口通信拓扑图
- 物理部署架构示意图

### 4.2 第二层：基于真实 IR 的增强 Benchmark

从真实图的 IR 出发，做可控结构扰动，而不是随机造图。

增强方式包括：

- 增加节点
- 删除节点
- 改变节点文本长度
- 增加跨模块边
- 增加底部资源模块
- 增加双向边
- 增加 fan-in / fan-out
- 增加 compound group
- 注入重复关系
- 注入反向关系
- 注入错误跨模块关系

这一层用于模拟 LLM/Qwen 在低数据场景下抽取不稳定时，renderer 是否仍然能保持几何稳定。

### 4.3 第三层：Mock Stress Benchmark

程序化生成复杂图，用来压测通用渲染规则。

当前 architecture flowchart 已经有：

- swimlane mock 10 个
- DFD mock 10 个
- compound mock 10 个

mock stress 数据重点覆盖：

- 多泳道
- 多模块
- 高密度节点
- 多条边指向同一节点
- 双向边和重复边混合
- 跨模块密集交互
- 底部资源模块连接多个模块
- compound group 内外同时有边
- 长文本标签
- 短边大箭头
- 端口拥塞
- 边框贴线

这层样本不一定追求像真实业务图，而是为了把布局函数压到边界。

## 5. 数据增强思路

这个项目的数据增强不是直接生成图片，而是基于 IR 和空间原语做增强。

整体过程：

```text
真实文档 / Markdown
  -> LLM/Qwen 抽取 IR
  -> IR validator
  -> 空间原语增强
  -> renderer
  -> XML/SVG geometry check
  -> screenshot human QA
```

增强维度包括：

### 5.1 语义增强

- 同义节点名
- 长短标签替换
- 模块别名
- 关系描述变化
- 数据流标签变化

### 5.2 拓扑增强

- 链式结构
- 树形结构
- 回环结构
- 双向边
- 汇聚结构
- 发散结构
- 跨模块结构

### 5.3 布局增强

- 模块数量变化
- 模块顺序变化
- 泳道数量变化
- 底部资源模块
- compound group
- dense layout
- sparse layout

### 5.4 错误增强

模拟 LLM/Qwen 抽取错误：

- 重复边
- 反向边
- 边方向错误
- 错误跨模块关系
- 节点归属错误
- 多余关系

目标是验证：即使 IR 抽取有噪声，renderer 也不能出现重叠、错乱、箭头乱飞。

### 5.5 视觉压力增强

- 长文本
- 短边
- 大量边
- 多端口连接
- 贴边连接
- 密集模块
- 线与文字接近
- 线与模块边界接近

## 6. 评估体系

评估分为三类：IR 抽取评估、渲染几何评估、人工视觉评估。

### 6.1 IR 抽取评估

评估 LLM/Qwen 从 Markdown/DOCX 抽取结构化 JSON 的质量。

指标包括：

- node precision / recall
- edge precision / recall
- container precision / recall
- group precision / recall
- edge direction accuracy
- graph type classification accuracy
- lane/module assignment accuracy
- compound membership accuracy

如果有 gold JSON，则直接比对。

如果没有 gold JSON，则人工抽样标注。

### 6.2 渲染几何评估

用 SVG/XML 做自动几何检查。

当前重点检查：

- node overlap
- edge crosses node
- edge runs through label
- edge overlaps container border
- edge touches node border
- duplicate polyline
- overlapping edge segment
- edge crossing
- port congestion
- long detour
- too many bends
- non-orthogonal segment
- label overlaps node
- label overlaps container title
- label touches container border

这些检查用于保证图至少几何上可读，不会出现明显压线、重叠、错乱。

### 6.3 人工视觉评估

自动检查不能完全代替人工检查。

人工截图检查重点包括：

- 语义是否符合原图
- 箭头方向是否自然
- 能直连的边是否直连
- 跨模块线是否走最短可读路径
- 模块内是否避免多余虚线
- 底部资源模块是否从底部接入
- 箭头端口是否分散
- 是否存在文字被线穿过
- 是否存在边框压线
- 是否接近人工绘图习惯

可以用 1-5 分 Likert scale，也可以做 pairwise preference：

```text
ours vs Graphviz
ours vs Mermaid
ours vs previous renderer
ours vs reference image
```

## 7. 当前工作的核心价值

这个 benchmark 的核心价值不是“大规模数据”，而是低数据下的可控评估。

核心组合是：

```text
少量真实图
+ 空间原语
+ 可控 mock
+ IR 标准化
+ SVG/XML 几何校验
+ 人工截图复核
```

它可以回答：

- 没有大量真实图，怎么评估图表生成？
- LLM/Qwen 抽取 JSON 错了，renderer 是否还能保持稳定？
- 图的语义正确和视觉可读如何分开评估？
- 自动 SVG/XML 检查能发现哪些人工会发现的问题？
- 哪些问题必须保留人工截图检查？
- 不同图类型应该共用哪些规则，又应该分离哪些 renderer？
- Graphviz、Mermaid、自研 renderer 分别适合哪些图？

## 8. 可以写进论文的表述

这个工作可以表述为：

> We propose a low-data benchmark and rendering framework for document-to-diagram generation. Instead of relying on large-scale annotated diagram datasets, we use a small set of real document diagrams as gold seeds, augment them through spatial primitives and controlled IR perturbations, and evaluate the end-to-end pipeline from Markdown/DOCX to structured IR and editable SVG/PNG using both geometry validators and human visual inspection.

中文表述：

> 本项目提出一个面向低数据场景的文档到图表生成 benchmark 与渲染框架。该框架不依赖大规模标注图像，而是以少量真实文档图为 gold seed，通过空间原语驱动的数据增强、mock stress 测试、IR 校验、SVG/XML 几何验证和人工截图审查，系统评估从 Markdown/DOCX 到结构化 IR 再到可编辑 SVG/PNG 的端到端图表生成质量。

## 9. 一句话总结

这个 project 是一个 low-data diagram generation benchmark and rendering framework。它通过少量真实文档图作为 gold seed，结合空间原语驱动的数据增强、mock stress 测试、IR 校验、SVG/XML 几何验证和人工截图审查，系统评估从 md/docx 到 JSON/IR 再到可编辑 SVG/PNG 的端到端图表生成质量。
