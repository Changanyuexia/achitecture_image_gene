# Architecture Flowchart Renderer

这个目录是架构流程图渲染与验收交付包。它把 Markdown/Qwen 抽取后的结构化 IR 渲染成 SVG/PNG，并用几何校验脚本检查是否存在压边、穿节点、线段重叠、端口拥挤、文字被线穿过等问题。

本次最终交付只保留 `outputs/final/`。该目录下 4 类最终样例均已重新渲染并通过几何校验：

| Case | 图类型 | 输入 IR | 输出目录 | 当前结果 |
| --- | --- | --- | --- | --- |
| `01_swimlane` | 图11 跨职能泳道流程示意图 | `data/跨职能泳道流程图/跨职能泳道流程图_hybrid_ir.json` | `outputs/final/01_swimlane/` | `errors=0,warnings=0` |
| `02_dfd` | 图22 数据流程（DFD）示意图 | `data/数据流程DFD图/数据流程DFD图_manual_ir.json` | `outputs/final/02_dfd/` | `errors=0,warnings=0` |
| `03_physical_deployment` | 图26 物理部署架构示意图 | `data/物理部署架构示意图/物理部署架构示意图_manual_ir.json` | `outputs/final/03_physical_deployment/` | `errors=0,warnings=0` |
| `04_compound` | Compound / 模块分组流程图能力示例 | `data/mock_stress_ir_v2/compound_03_case.json` | `outputs/final/04_compound/` | `errors=0,warnings=0` |

## Directory Contents

```text
architecture flowchart/
  README.md
  ARCHITECTURE_FLOWCHART_RENDERING_RULES.md
  data/
    跨职能泳道流程图/
    数据流程DFD图/
    物理部署架构示意图/
    mock_stress_ir_v2/
    physical_deployment_mock/
    manual_ir/
  docs/
    spatial_primitives.md
  scripts/
    render_architecture_flowchart_template.py
    render_physical_deployment.py
    validate_svg_geometry.py
    run_final_verification.py
    run_mock_render_stress.py
    run_qwen_architecture_flowchart.py
    run_qwen_physical_deployment.py
  src/
    architecture_flowchart_validation.py
  outputs/
    final/
      verification_report.md
      verification_summary.json
      01_swimlane/
      02_dfd/
      03_physical_deployment/
      04_compound/
```

## What Was Fixed

- 对所有最终架构流程图重新跑真实图类型渲染，并逐图检查 SVG/PNG。
- 修复跨模块边端口避障：跨边选源端口时同时考虑目标端口占用，减少端口挤压和贴边。
- 收紧容器边框压边判定，避免把清晰留白的近边路线误报为压边。
- 对反馈闭环边保留语义化交叉容忍，不把明显的反馈回路当成普通路线错误。
- 对跨泳道反馈边增加目标侧外部入口 stub，避免长反馈线竖向贴到节点边界端口。
- 对同端口延续线段做几何去噪，避免把同一路由的短重合延续误判为多条线压线。
- 新增 `scripts/run_final_verification.py`，一条命令即可清理、渲染、校验并生成最终报告。
- 清理旧的中间输出、旧 QA 报告、pycache 和系统临时文件，交付包只保留最终结果和必要源码/数据。

## Quick Verification

在仓库根目录执行：

```bash
cd /Users/mengqianru/Downloads/design-doc-generator
python3 'dataset_build/architecture flowchart/scripts/run_final_verification.py' --clean
```

预期结果：

```text
01_swimlane: errors=0, warnings=0
02_dfd: errors=0, warnings=0
03_physical_deployment: errors=0, warnings=0
04_compound: errors=0, warnings=0
```

报告会写入：

```text
dataset_build/architecture flowchart/outputs/final/verification_report.md
dataset_build/architecture flowchart/outputs/final/verification_summary.json
```

## Full Regression Verification

如果要连同 mock 压测一起验收，执行：

```bash
cd /Users/mengqianru/Downloads/design-doc-generator
python3 'dataset_build/architecture flowchart/scripts/run_final_verification.py' --clean --regression
```

预期结果：

```text
Final cases: all errors=0, warnings=0
30 architecture mock cases: errors=0, warnings=0, severe=0
3 physical-deployment mock cases: errors=0, warnings=0
```

`--regression` 会临时生成压测输出目录。交付前可以删除：

```bash
rm -rf \
  'dataset_build/architecture flowchart/outputs/safety_check' \
  'dataset_build/architecture flowchart/outputs/physical_mock_check'
```

## Verify Each Final Graph

逐图验收时可以直接打开 PNG，也可以对 SVG 重新跑几何校验。

### 01 Swimlane

```bash
python3 'dataset_build/architecture flowchart/scripts/validate_svg_geometry.py' \
  'dataset_build/architecture flowchart/outputs/final/01_swimlane/01_swimlane.svg' \
  --out 'dataset_build/architecture flowchart/outputs/final/01_swimlane/geometry_check.json'
```

人工检查重点：泳道边框不被线压住，跨模块虚线不穿节点，底部反馈线不贴节点边框。

### 02 DFD

```bash
python3 'dataset_build/architecture flowchart/scripts/validate_svg_geometry.py' \
  'dataset_build/architecture flowchart/outputs/final/02_dfd/02_dfd.svg' \
  --out 'dataset_build/architecture flowchart/outputs/final/02_dfd/geometry_check.json'
```

人工检查重点：数据资源区连线独立清晰，不出现多余横向总线，箭头不压模块边框。

### 03 Physical Deployment

```bash
python3 'dataset_build/architecture flowchart/scripts/validate_svg_geometry.py' \
  'dataset_build/architecture flowchart/outputs/final/03_physical_deployment/03_physical_deployment.svg' \
  --out 'dataset_build/architecture flowchart/outputs/final/03_physical_deployment/geometry_check.json'
```

人工检查重点：部署分区边界清楚，跨区线不穿节点，边标签不被线穿过。

### 04 Compound

```bash
python3 'dataset_build/architecture flowchart/scripts/validate_svg_geometry.py' \
  'dataset_build/architecture flowchart/outputs/final/04_compound/04_compound.svg' \
  --out 'dataset_build/architecture flowchart/outputs/final/04_compound/geometry_check.json'
```

人工检查重点：内部 group 与大容器边界不压线，组内闭环和组间关系不穿节点。

## Qwen Extraction Note

`run_qwen_architecture_flowchart.py` 和 `run_qwen_physical_deployment.py` 保留为在线抽取实验入口。真实 Markdown 通过 Qwen 抽取时会受网络、模型输出长度和 JSON 截断影响，DFD 曾出现无效/截断 JSON，所以最终交付基线使用已经校对过的 deterministic IR。这样同事拿到 zip 后可以离线复现同一批 SVG/PNG 与几何校验结果。

## Output Files

每个最终 case 目录中包含：

- `*.svg`：最终矢量图
- `*.png`：最终截图图
- `hybrid_ir.json`：本次渲染使用的 IR 副本
- `geometry_check.json`：SVG 几何校验结果
- `validation.json`：IR 结构校验结果，物理部署图使用专用渲染器时可能没有该文件
- `render_report.json`：渲染过程摘要，物理部署图使用专用渲染器时可能没有该文件

交付验收以 `outputs/final/verification_summary.json` 为准。
