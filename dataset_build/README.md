# Diagram Dataset Build Handoff

这个目录是“技术文档图生成”当前可交付版本。项目目标不是让 LLM 直接画图，而是：

```text
Markdown / DOCX 文本
  -> LLM/Qwen 抽取结构化 IR/JSON
  -> 本地 validator 校验与规范化
  -> 按图类型调用确定性 renderer
  -> 生成可检查的 XML/SVG/PNG
  -> 几何校验 + 人工截图检查
```

核心原则：

- LLM 负责抽取结构，不直接负责布局。
- renderer 负责确定性布局和可编辑图代码生成。
- validator 负责发现重叠、压线、穿字、错边、重复边等问题。
- 不同图族使用不同的 schema 和 renderer，不硬套一套模板。

## 1. 当前支持的图类型

### 1.1 架构图家族

目录：

```text
dataset_build/architecture
```

支持类型：

- 总体架构图
- 功能架构图
- 技术架构图
- 数据架构图
- 树型组成结构图

技术路线：

```text
MD -> architecture JSON -> validator -> draw.io XML / SVG / PNG
```

适合场景：

- 分层架构
- 系统组成
- 功能模块分区
- 技术栈分层
- 数据域/数据资源分层
- 树型组成结构

关键代码：

```text
architecture/src/
architecture/scripts/run_architecture_pipeline.py
architecture/scripts/render_drawio_xml_to_svg.py
architecture/scripts/validate_render_quality.py
```

验收数据：

```text
architecture/data/
architecture/templates/
architecture/outputs/architecture_tests/
```

### 1.2 流程图家族

目录：

```text
dataset_build/flowchart
```

支持类型：

- 系统功能逻辑流程图
- 算法流程图
- 状态转移图
- 页面流转交互图

技术路线：

```text
MD -> typed_graph_ir -> validator -> Graphviz DOT -> 后处理 SVG -> 几何校验 -> PNG
```

适合场景：

- 有明确开始/结束的业务流程
- 判断分支
- 合流
- 循环
- 状态迁移
- 页面跳转
- 算法步骤

关键代码：

```text
flowchart/src/typed_graph_validation.py
flowchart/src/graphviz_renderer_registry.py
flowchart/src/graphviz_svg_postprocessor.py
flowchart/scripts/validate_flowchart_svg_geometry.py
flowchart/scripts/render_typed_graph_with_graphviz.py
flowchart/scripts/run_flowchart_mock_stress.py
flowchart/scripts/run_qwen_with_validator_loop.py
```

验收数据：

```text
flowchart/data/
flowchart/outputs/safety_check/
```

### 1.3 架构流程图家族

目录：

```text
dataset_build/architecture flowchart
```

支持类型：

- 数据流程图 / DFD
- 跨职能泳道流程图
- compound / 模块分组流程图
- 物理部署架构示意图

技术路线：

```text
MD -> architecture_flowchart_ir -> validator -> custom SVG renderer -> SVG / PNG
```

适合场景：

- 系统模块分区 + 模块内流程
- 跨模块/跨泳道交互
- 底部资源模块
- compound group
- 模块内实线、跨模块虚线
- 需要端口分配和正交路由的架构流程混合图

关键代码：

```text
architecture flowchart/scripts/render_architecture_flowchart_template.py
architecture flowchart/scripts/validate_svg_geometry.py
architecture flowchart/scripts/run_mock_render_stress.py
architecture flowchart/scripts/render_physical_deployment.py
architecture flowchart/src/architecture_flowchart_validation.py
```

当前核心规则：

- 模块内边使用实线。
- 跨模块边使用虚线。
- 重复边合并。
- 反向边合并为双向边。
- 跨模块关系按模块对合并，减少虚线爆炸。
- 节点有多候选端口，优先中心到中心，冲突时选择最低代价端口。
- 正交路由，禁止斜线。
- 几何校验会检查线穿节点、线穿文字、线压边框、重复线段、端口拥塞等问题。

验收数据：

```text
architecture flowchart/data/
architecture flowchart/outputs/safety_check/
```

### 1.4 UML 时序图

目录：

```text
dataset_build/uml sequence
```

支持类型：

- 模块交互时序图
- participant / lifeline / message sequence 图

技术路线：

```text
MD -> sequence IR -> UML sequence renderer -> SVG / PNG
```

说明：

时序图不属于架构流程图，不再用泳道流程模板渲染。它使用独立的 lifeline 布局：

- participant header
- 竖向 lifeline
- 水平消息箭头
- 返回消息虚线
- 时间自上而下推进

关键代码：

```text
uml sequence/scripts/render_uml_sequence.py
architecture flowchart/scripts/run_sequence_mock_stress.py
```

验收数据：

```text
uml sequence/data/
uml sequence/outputs/safety_check/
```

### 1.5 UML 用例图

目录：

```text
dataset_build/usecase
```

支持类型：

- 带系统边界的角色与功能用例图
- actor 到 use case 的 association
- use case 之间的 include / extend / generalization

技术路线：

```text
MD -> Qwen/manual use_case_ir -> validator -> UML usecase SVG renderer -> SVG / PNG
```

说明：

用例图不走普通流程图 renderer。流程图表达“步骤顺序”，用例图表达“角色、系统边界、功能用例和用例依赖”，因此单独使用 actor、system boundary、ellipse、association、dependency 原语。

关键代码：

```text
usecase/scripts/run_qwen_usecase.py
usecase/scripts/render_usecase.py
```

验收数据：

```text
usecase/data/UML用例图/
usecase/outputs/
```

### 1.5 接口通信拓扑图

目录：

```text
dataset_build/architecture flowchart
```

支持类型：

- 内部接口通信拓扑图
- 外部接口通信拓扑图

技术路线：

```text
MD -> interface topology IR -> black/white topology profile -> SVG / PNG
```

说明：

接口拓扑图不硬套彩色架构流程图模板。它走独立黑白 topology profile，强调：

- 外部环境
- 系统边界
- 入口模块
- hub / 核心处理模块
- 右侧资源或管理汇聚模块
- 接口方向和拓扑连接

关键代码：

```text
architecture flowchart/scripts/render_internal_interface_topology.py
architecture flowchart/scripts/run_internal_interface_mock_stress.py
```

验收数据：

```text
architecture flowchart/data/mock_internal_interface_ir/
architecture flowchart/outputs/safety_check/internal_interface_mock_stress/
```

### 1.6 时间类图

目录：

```text
dataset_build/time
```

支持类型：

- 甘特图

技术路线：

```text
MD / JSON -> time IR -> Gantt renderer -> SVG / PNG
```

关键代码：

```text
time/scripts/render_gantt.py
time/scripts/run_gantt_mock_stress.py
```

验收数据：

```text
time/data/
time/outputs/safety_check/
```

## 2. 暂未作为稳定交付的类型

第二批计划中，但当前不作为稳定交付主能力：

- ER 图
- 类图
- 数据结构图
- 组织架构图
- WBS
- 路线图

建议后续分别走 structure / hierarchy / time 原语，不要混入架构流程图 renderer。

## 3. 当前目录结构

```text
dataset_build/
  README.md
  LOW_DATA_DIAGRAM_BENCHMARK.md
  DIAGRAM_WORK_HANDOFF.md
  REGRESSION_STATUS_2026-06-04.md

  architecture/
    data/
    scripts/
    src/
    templates/
    outputs/architecture_tests/

  flowchart/
    data/
    scripts/
    src/
    templates/
    outputs/safety_check/

  architecture flowchart/
    data/
    docs/spatial_primitives.md
    scripts/
    src/
    outputs/safety_check/

  uml sequence/
    data/
    scripts/
    outputs/safety_check/

  time/
    data/
    scripts/
    outputs/safety_check/
```

## 4. 主要验证命令

### 4.1 架构图

```bash
python3 dataset_build/architecture/scripts/run_all_architecture_md.py \
  --data-dir dataset_build/architecture/data \
  --out-dir dataset_build/architecture/outputs/architecture_tests \
  --model qwen/qwen3.6-27b \
  --clean
```

### 4.2 流程图

```bash
python3 dataset_build/flowchart/scripts/run_flowchart_mock_stress.py
```

### 4.3 架构流程图

```bash
python3 'dataset_build/architecture flowchart/scripts/run_mock_render_stress.py'
```

当前架构流程图 mock 覆盖：

- DFD 10 个
- 跨职能泳道 10 个
- compound/module 分组 10 个

### 4.4 接口通信拓扑图

```bash
python3 'dataset_build/architecture flowchart/scripts/run_internal_interface_mock_stress.py'
```

当前接口拓扑 mock 覆盖 100 个。

### 4.5 UML 时序图

```bash
python3 'dataset_build/architecture flowchart/scripts/run_sequence_mock_stress.py'
```

该脚本会调用：

```text
dataset_build/uml sequence/scripts/render_uml_sequence.py
```

当前 sequence mock 覆盖 10 个。

### 4.6 甘特图

```bash
python3 dataset_build/time/scripts/run_gantt_mock_stress.py
```

## 5. 渲染质量检查重点

自动几何检查重点包括：

- 节点重叠
- 线穿节点
- 线穿文字
- 线压节点边框
- 线压容器边框
- 重复线
- 反向重复边
- 边交叉
- 端口拥塞
- 路径过长
- 折点过多
- 非正交线段
- 边标签压节点
- 边标签压模块标题

人工截图检查重点包括：

- 箭头方向是否符合语义。
- 能直连的边是否直连。
- 跨模块线是否走可读路径。
- 模块内是否没有多余虚线。
- 文字是否被线穿过。
- 边是否压住框或标题。
- 图是否符合中文技术文档常见画法。

## 6. 打包说明

交付给同事时建议打包整个 `dataset_build/` 目录。

已清理内容：

- `.DS_Store`
- `__pycache__`
- `*.pyc`
- 旧的临时 zip 包
- `flowchart/outputs/` 下非 `safety_check` 的历史试验输出

保留内容：

- 源码
- schema / validator / renderer
- prompt 和 pipeline 脚本
- 原始/人工/ mock 数据
- 当前 `outputs/safety_check` 验收结果
- README 和 benchmark 文档

## 7. Low-Data Benchmark 定位

本项目的 benchmark 思路不是依赖大量真实图，而是：

```text
少量真实文档图
  + 空间原语
  + 可控 mock stress
  + IR validator
  + XML/SVG 几何校验
  + 人工截图复核
```

详细说明见：

```text
LOW_DATA_DIAGRAM_BENCHMARK.md
```
