# 流程图生成流程

流程图流程：

```text
MD -> typed_graph_ir.json -> 本地 validator -> Graphviz DOT -> 后处理 SVG -> 几何校验 -> PNG
```

流程图不让 Qwen 直接画图。Qwen 只负责从 MD 中抽取节点和边；本地 validator 检查结构是否合理；renderer 把 JSON 转成 DOT；Graphviz 只负责初始布局；SVG postprocessor 负责确定性修正边端口、正交折线、标签位置和节点避障；几何校验负责拦截任何“边线穿过非端点节点/文本框”的结果，最终 PNG 必须从后处理后的 SVG 转出。

## 当前状态

截至 2026-05-28，流程图两段式 v1 链路已经具备独立 Stage I / Stage II 入口：

- 已有 `flowchart/src/stage1_v1_runner.py` 和 `flowchart/scripts/run_stage1_v1.py`，支持从 MD 抽取 `stage1/typed_graph_ir.json`，不执行渲染。
- 已有 `flowchart/src/pipeline_v1_runner.py` 和 `flowchart/scripts/run_pipeline_v1.py`，支持从 `typed_graph_ir.json` 直接切入阶段 II。
- 已有 `flowchart/src/flowchart_normalizer.py`，用于确定性补齐默认字段和兼容旧字段。
- 已有 `flowchart/src/typed_graph_validation.py`，阶段 II 会先做本地结构校验，校验失败时不生成 DOT。
- 已有 `flowchart/src/graphviz_renderer_registry.py`，按 `visual_profile=flowchart` 或流程图 `diagram_type` 选择默认 Graphviz renderer。
- 已有 `flowchart/src/graphviz_svg_postprocessor.py`，在 Graphviz 输出 SVG 后修正边路径、端口锚点、标签位置和节点避障；其中 `validate_flowchart_svg_geometry` 会检查边线是否穿过非端点节点框。
- 已有 `flowchart/scripts/validate_flowchart_svg_geometry.py`，可对单个 SVG 或输出目录做几何校验，发现穿框即失败。
- 默认 Graphviz renderer 已切换为军工严谨风格：自上而下布局、开始/结束圆角矩形、判断菱形、处理/输出直角矩形、数据存储圆柱、分支标签、数据流绿虚线、反馈虚线和严格横平竖直连线。
- 2026-05-28 已补强 Stage II 判断路由规则：两分支复杂度均衡时，必须从判断节点左右顶点水平外出后竖向落到目标顶点，不从底端出线；只有分支明显不均衡时，较重分支才走底部主线、较轻分支走侧边。分支标签贴近对应竖线；同 rank 分支后继优先走侧向端口，避免短横线与节点边框重叠；数据存储节点可作为旁路数据汇，不强制进入主控制流。
- 2026-05-28 已补强 Stage II 终止规则：多个 `end` 节点会确定性归并到唯一结束节点；异常终止、失败终止和正常终止分支先在结束节点上方汇合，再用竖线接入“结束”上边中心，避免连接到结束节点左右边。主线接入结束节点时保留 rank 约束；若同一判断还存在侧边反馈分支，则用不可见布局约束把反馈节点排在结束节点上方，避免结束节点与反馈节点同层。
- 2026-05-28 已补强 SVG 端点软对齐：开始/结束节点不再强制百分百落在全局中线，允许在容差内对齐到相邻节点中心；接近目标中心的竖向普通边可直接吸附到目标上边，减少为强制居中产生的小折线。
- 兼容入口 `run_qwen_with_validator_loop.py`、`validate_typed_graph_no_gt.py`、`render_typed_graph_with_graphviz.py` 继续保留；其中渲染入口已统一走 normalizer、SVG postprocessor 和几何校验，不再允许 Graphviz 原始 PNG 绕过后处理。

## 两段式架构设计

流程图按与架构图一致的两段式思路演进，但保持目录和实现独立：

```text
阶段 I：MD -> typed_graph_ir.json
阶段 II：typed_graph_ir.json -> Graphviz DOT -> 后处理 SVG -> 几何校验 -> PNG
```

### 阶段 I：语义抽取

阶段 I 允许调用 Qwen，但只负责把技术文档抽取成 typed graph IR：

```text
input.md
-> build prompt
-> Qwen 抽取 typed graph IR
-> flowchart normalizer
-> typed graph validator
-> repair loop
-> stage1/typed_graph_ir.json
-> stage1/extraction_report.json
```

阶段 I 的边界：

- Qwen 只输出 `typed_graph_ir/v1` JSON，不输出 DOT/XML/SVG。
- normalizer 只做确定性字段规整，例如补默认字段、规整 `kind`、清理空 label，不生造业务节点。
- validator 只输出结构 checklist，不引入 ground truth。
- repair loop 只能基于 MD 原文、当前 JSON 和 checklist 做最小修复。
- 阶段 I 的正式产物是 `stage1/typed_graph_ir.json`。

### 阶段 II：确定性绘制

阶段 II 不再调用 Qwen，只读取 typed graph IR 并本地绘制：

```text
stage1/typed_graph_ir.json
-> graphviz renderer registry
-> selected renderer
-> stage2/graphviz/diagram.dot
-> Graphviz
-> stage2/graphviz/diagram.svg
-> SVG postprocessor
-> geometry validator
-> stage2/graphviz/diagram.png
-> stage2/graphviz/render_report.json
```

阶段 II 的边界：

- renderer 不读取 MD，只读取 `typed_graph_ir.json`。
- Graphviz DOT 是流程图的渲染中间产物，对应架构图链路中的 draw.io XML。
- 后续调布局、样式、分支汇聚、泳道和状态转移时，应优先支持 `--dry-run-input typed_graph_ir.json` 从阶段 II 切入。
- SVG 后处理只处理 Graphviz 已生成的图形产物，不改变 typed graph IR，也不引入 LLM。
- PNG 只能由后处理后的 SVG 转出；禁止在后处理失败或缺少 SVG 转 PNG 工具时回退到 Graphviz 原始 PNG。

当前核心模块：

```text
flowchart/src/
  stage1_v1_runner.py
  flowchart_normalizer.py
  typed_graph_validation.py
  graphviz_renderer_registry.py
  graphviz_svg_postprocessor.py
  pipeline_v1_runner.py

flowchart/scripts/
  run_stage1_v1.py
  run_pipeline_v1.py
  validate_typed_graph_no_gt.py
  render_typed_graph_with_graphviz.py
```

当前 `run_qwen_with_validator_loop.py` 是可运行的端到端兼容入口，但最终渲染已经统一接入 normalizer、SVG postprocessor 和几何校验；v1 runner 和 CLI 是推荐的两段式验证入口。

## 当前示例

```text
data/docx_figures/逻辑与运行类/流程说明图/系统功能逻辑流程示意图.md
data/docx_figures/逻辑与运行类/流程说明图/示例五_项目提报数据汇总功能部件处理流程.md
data/docx_figures/逻辑与运行类/流程说明图/示例六_拦截率分析模型流程图.md
data/two_stage_acceptance/simple_linear_文档归档流程.md
data/two_stage_acceptance/medium_branch_材料校验流程.md
data/two_stage_acceptance/complex_merge_feedback_任务协同流程.md
data/two_stage_acceptance/docx_example_05_项目提报数据汇总功能部件处理流程.md
data/two_stage_acceptance/docx_example_06_拦截率分析模型流程图.md
data/two_stage_acceptance/mil_simple_01_装备巡检登记流程.md
data/two_stage_acceptance/mil_simple_02_训练计划审批流程.md
data/two_stage_acceptance/mil_general_03_通信链路状态处置流程.md
data/two_stage_acceptance/mil_general_04_靶场训练安全检查流程.md
data/two_stage_acceptance/mil_general_05_保障物资领用归还流程.md
data/two_stage_acceptance/mil_complex_06_装备故障诊断维修闭环流程.md
data/two_stage_acceptance/mil_complex_07_任务协同态势上报流程.md
data/two_stage_acceptance/mil_complex_08_应急保障物资调拨流程.md
data/two_stage_acceptance/mil_complex_09_多源资料审核分发流程.md
data/two_stage_acceptance/mil_complex_10_联合演训复盘评估流程.md
```

## typed graph IR

流程图中间表示包含：

- nodes：开始、结束、处理、判断、汇聚、输出、数据存储、模块、外部实体等节点。
- edges：控制流、分支、汇聚、数据流、反馈等连线。
- evidence：每个节点和边对应的 MD 原文证据。
- layout_constraints：可选布局约束，用于影响 Graphviz 排列。

## validator

validator 不依赖 ground truth，主要检查：

- edge 端点是否存在。
- 是否有孤立节点。
- start 是否能到 end。
- decision 是否有两个以上分支。
- merge 是否真的有多个输入。
- data_store 可作为旁路数据汇，只要与流程存在入边即可，不要求继续通向结束节点。
- evidence 是否来自原始 MD。
- dead-end 是否合理。

如果校验失败，会把 checklist 反馈给 Qwen。Qwen 只能基于上一轮 JSON 做最小修复，不能重新编造流程。

## Graphviz 的作用

renderer 负责把 typed graph IR 翻译成 DOT，决定节点形状、颜色、边样式和 rank 约束。Graphviz 负责自动计算初始布局，包括节点坐标、分支展开、汇聚收敛和初始箭头路径。SVG postprocessor 负责把 Graphviz 的边路径规整为只含 `M/L` 的正交折线，并修正端口锚点、标签位置和节点避障。几何校验会解析 SVG 节点框与边线段，任何边线穿过非端点节点框都会让渲染失败。

默认样式规则：

- 全局方向：`rankdir=TB`，自上而下展开。
- 连线：`splines=ortho` 只作为初始路由；SVG 后处理保证边路径横平竖直、无曲线边，并在默认端口被障碍堵住时自动重选端口、改走外侧通道；分支边保留标签；反馈边使用紫色虚线；数据流边使用绿色虚线且不参与主控制流约束。
- 开始节点：圆角矩形，固定名称“开始”，浅蓝底，深蓝边。
- 结束节点：圆角矩形，固定名称“结束”，浅灰蓝底，灰边。
- 处理节点：直角矩形，浅蓝底，深蓝边。
- 判断节点：菱形，浅黄底，棕黄边。
- 输出节点：直角矩形，浅红底，红棕边。
- 数据存储节点：圆柱，浅绿底，深绿边；`kind=data_store` 或 `visual_hint` 为 `data_store` / `database` / `cylinder` 时优先生效。

布局与标签规则：

- 普通非判断节点多分支时，从节点底部中心单点出线，先向下再左右分叉到各目标节点。
- 判断节点从顶点接收；两分支复杂度均衡时，分支从左/右顶点水平外出后，沿目标侧竖线直接落到目标节点上边中心，避免先向内回拐，也避免一条分支从底端出线。只有分支明显不均衡时，较重分支走底部主线，较轻分支走侧边。
- 同一判断的左右分支如果后续在同 rank 上发生普通流转或汇聚，后继边优先使用侧向端口并取消 rank 约束，避免短横线与节点边框或其他分支线重合。
- 非判断节点普通流转尽量使用上边中心接收、下边中心触发。
- 结束节点全图唯一；如果 Stage I 抽取出多个结束节点，Stage II normalizer 选择路径最深的结束节点作为 canonical end，并将其他终止分支重定向到该节点；多个分支接入同一个结束节点时，先在结束节点上方汇合，再竖直连到结束节点上边中心。主线接入结束节点时保留 rank 约束，侧边反馈节点通过不可见布局边排在结束节点上方。
- 横向边标签单行贴近横线；判断侧分支标签贴近竖线；普通竖向边标签逐字竖排，放在线左侧或右侧，避免压线。
- 汇聚边根据来源位置接入目标节点左侧、上侧或右侧端口。
- 数据存储节点采用圆柱样式，可通过 `data_flow` 边与处理节点同 rank 放置在侧边；数据存储旁路边不作为主流程路径，也不要求从数据存储继续连到结束节点。
- 开始/结束节点允许在全局中线附近软对齐到相邻节点中心，不强制绝对居中；接近中心的竖向边可吸附到目标上边对应 x 坐标，避免视觉上无意义的小折线。
- 所有节点，包括开始/结束椭圆、处理框、判断菱形、输出框、数据圆柱，都会作为避障对象。边只允许接触自身 source/target，不能穿过第三方节点或文本框。

## 运行命令

阶段 I，从 MD 抽取 typed graph IR，不执行渲染：

```bash
python3 dataset_build/flowchart/scripts/run_stage1_v1.py \
  dataset_build/flowchart/data/docx_figures/逻辑与运行类/流程说明图/系统功能逻辑流程示意图.md \
  --diagram-type 系统/功能逻辑流程图 \
  --model qwen/qwen3.6-27b \
  --out-dir dataset_build/flowchart/outputs/pipeline_v1 \
  --run-name 系统功能逻辑流程示意图
```

阶段 II 离线 dry-run，从已有 typed graph IR 切入，不调用 Qwen：

```bash
python3 dataset_build/flowchart/scripts/run_pipeline_v1.py \
  --dry-run-input dataset_build/flowchart/outputs/pipeline_v1/系统功能逻辑流程示意图/stage1/typed_graph_ir.json \
  --out-dir dataset_build/flowchart/outputs/pipeline_v1 \
  --run-name 系统功能逻辑流程示意图
```

如需把 Graphviz 缺失视为失败，增加 `--require-graphviz`。

几何校验已有 SVG 或输出目录：

```bash
python3 dataset_build/flowchart/scripts/validate_flowchart_svg_geometry.py \
  dataset_build/flowchart/outputs/safety_check
```

全量回归：

```bash
python3 dataset_build/flowchart/scripts/run_flowchart_mock_stress.py
python3 dataset_build/flowchart/scripts/validate_flowchart_svg_geometry.py \
  dataset_build/flowchart/outputs/safety_check/mock_stress
python3 dataset_build/flowchart/scripts/run_two_stage_acceptance_stage2.py
python3 dataset_build/flowchart/scripts/validate_flowchart_svg_geometry.py \
  dataset_build/flowchart/outputs/safety_check/two_stage_acceptance_stage2
```

旧端到端示例入口仍可用：

```bash
python3 dataset_build/flowchart/scripts/run_qwen_with_validator_loop.py \
  dataset_build/flowchart/data/docx_figures/逻辑与运行类/流程说明图/系统功能逻辑流程示意图.md \
  --diagram-type 系统/功能逻辑流程图 \
  --model qwen/qwen3.6-27b \
  --out-dir dataset_build/flowchart/outputs/examples \
  --run-name 系统功能逻辑流程示意图
```

## 输出目录

```text
outputs/examples/系统功能逻辑流程示意图/
  input.md
  summary.json
  final/
    typed_graph_ir.json
    validation.json
    diagram.dot
    diagram.svg
    diagram.png

outputs/pipeline_v1/系统功能逻辑流程示意图/stage2/graphviz/
  typed_graph_ir.normalized.json
  validation.json
  diagram.dot
  diagram.svg
  diagram.png
  render_report.json

outputs/pipeline_v1_docx_examples/示例五_项目提报数据汇总功能部件处理流程/
  stage1/
    typed_graph_ir.json
    extraction_report.json
  stage2/graphviz/
    typed_graph_ir.normalized.json
    validation.json
    diagram.dot
    diagram.svg
    diagram.png
    render_report.json

outputs/pipeline_v1_docx_examples/示例六_拦截率分析模型流程图/
  stage1/
    typed_graph_ir.json
    extraction_report.json
  stage2/graphviz/
    typed_graph_ir.normalized.json
    validation.json
    diagram.dot
    diagram.svg
    diagram.png
    render_report.json
```

当前示例结果：Qwen 经过 2 轮抽取/修复，validator 通过，0 error，0 warning。

## 两段式验收记录

2026-05-26 已完成 3 个从简单到复杂的两段式验收案例：

| 案例 | Stage I | Stage II | 逻辑验收 |
|---|---:|---:|---|
| `simple_linear_文档归档流程.md` | 1 轮，5 nodes / 4 edges，0 error / 0 warning | DOT/SVG/PNG 已生成 | 线性开始、处理、输出、结束链路正确 |
| `medium_branch_材料校验流程.md` | 1 轮，8 nodes / 8 edges，0 error / 0 warning | DOT/SVG/PNG 已生成 | 完整/不完整两分支、补充材料 feedback 回路正确 |
| `complex_merge_feedback_任务协同流程.md` | 1 轮，14 nodes / 16 edges，0 error / 0 warning | DOT/SVG/PNG 已生成 | 三路单点分发、三路汇聚、条件判断、反馈闭环、入库和输出链路正确 |

验证命令：

```bash
python3 -m unittest discover flowchart/tests -p 'test_*.py'
python3 -m py_compile flowchart/src/stage1_v1_runner.py flowchart/scripts/run_stage1_v1.py flowchart/src/pipeline_v1_runner.py flowchart/scripts/run_pipeline_v1.py flowchart/src/graphviz_svg_postprocessor.py
```

2026-05-27 新增 docx 示例两段式重绘验收：

| 案例 | Stage I | Stage II | 逻辑验收 |
|---|---:|---:|---|
| `示例五_项目提报数据汇总功能部件处理流程.md` | 本地安全抽取，19 nodes / 20 edges，0 error / 0 warning | DOT/SVG/PNG 已生成 | 字段创建/选择、数据库旁路读取、格式化、聚合统计、成功/失败分支和可视化展示链路正确 |
| `示例六_拦截率分析模型流程图.md` | 本地安全抽取，14 nodes / 16 edges，0 error / 0 warning | DOT/SVG/PNG 已生成 | 分母为零、越界截断、多链路聚合、输出拦截概率结果链路正确 |

2026-05-28 最新回归覆盖 44 个测试点，重点覆盖开始/结束固定命名、唯一结束节点归并、多分支结束上方汇合、非判断多分支单点出线、判断均衡分支左右出线、非均衡重分支底部主线、判断分支端口锚定、判断侧分支外扩直落、同 rank 分支后继侧向端口、主线结束分支 rank 约束、反馈节点位于结束节点上方、开始/结束软对齐、竖向边轻微吸附、横竖标签规则、数据流旁路、数据存储侧边 rank、汇聚入口、反馈虚线、右侧反馈回环画布扩展、圆柱入线中心和 SVG 无曲线边。完整两段式验收产物写入 `flowchart/outputs/two_stage_acceptance_full_20260527/`，包含 15 个案例的 Stage I IR、Stage II normalized IR、DOT、SVG、PNG 和渲染报告；本轮 15 个案例 Stage II 均为 0 error / 0 warning。
