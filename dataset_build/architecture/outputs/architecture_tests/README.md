# 架构图测试输出

本目录是当前汇报用的架构图测试结果。当前已生成的是 12 个 `_mock` 泛化样本。

## 覆盖范围

- 总体架构图：3 个 mock，覆盖 6 层、8 层、12 层。
- 功能架构图：3 个 mock，覆盖 4 个、7 个、10 个子系统。
- 技术架构图：3 个 mock，覆盖 6 层、9 层、15 层。
- 数据架构图：3 个 mock，覆盖 6 域、9 域、12 域。

## 每个样本目录

- `input.md`: 输入技术文档。
- `architecture.json`: 本地规则修复、MD skeleton 对齐和校验后的最终 JSON。
- `{样本名}.xml`: 生成的 draw.io XML。
- `{样本名}.png`: XML 渲染预览图。
- `validation.json`: 单样本校验结果。

## 汇总

- `summary.json`: 12 个样本结构校验汇总，当前 12/12 通过。
- `render_quality_summary.json`: 渲染质量指标，当前无越界/重叠错误；两个极端长图仅保留比例 warning。
