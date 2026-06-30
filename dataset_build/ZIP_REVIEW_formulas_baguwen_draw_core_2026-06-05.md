# formulas-baguwen-Baguwen_draw_core-.zip 检查报告

检查对象：`/Users/mengqianru/Downloads/design-doc-generator/formulas-baguwen-Baguwen_draw_core-.zip`

检查时间：2026-06-05

## 结论

这个 zip 是一份更完整的 `Baguwen_draw_core` 快照，不是单纯输出包。它对我们最有价值的是流程图链路和架构图 XML 轨的一批成熟实现经验：

- 流程图已经形成两阶段链路：`MD -> typed_graph_ir.json -> normalizer -> validator -> Graphviz DOT -> 后处理 SVG -> 几何校验 -> PNG`。
- 流程图里有 `flowchart_normalizer.py`、`graphviz_renderer_registry.py`、`graphviz_svg_postprocessor.py`、`pipeline_v1_runner.py`，比当前目录的基础 Graphviz renderer 完整。
- zip 内置 15 个 `two_stage_acceptance` MD 验收样例，覆盖简单直线、分支汇聚、反馈闭环、数据存储旁路和军用复杂流程。
- 架构图部分包含更完整的 v2.7 轨道、XML 连接路由、测试和渲染质量校验，但当前项目里的架构图/架构流程图已经有后续改造，不能整目录覆盖。

## 与当前目录对比

### 当前 `dataset_build/flowchart`

当前流程图已有：

- `scripts/render_typed_graph_with_graphviz.py`
- `scripts/run_qwen_with_validator_loop.py`
- `scripts/validate_typed_graph_no_gt.py`
- `scripts/run_flowchart_mock_stress.py`
- `src/typed_graph_validation.py`
- `templates/GRAPH_IR_AND_GRAPHVIZ.md`
- 10 个 JSON mock stress IR

但当前流程图缺少 zip 里的几个关键能力：

- Stage II 独立 runner：从已有 IR 直接生成标准化 IR、DOT、SVG/PNG、`render_report.json`。
- IR normalizer：确定性补齐默认字段、兼容 `kind/semantic_type`、归并多个结束节点。
- Renderer registry：按 `visual_profile` / `diagram_type` 选择 Graphviz renderer。
- SVG postprocessor：对 Graphviz SVG 做端口重锚定、正交路径规整、箭头重绘、标签位置调整、节点避障和画布扩展。
- 几何校验：对后处理 SVG 做边线/节点框相交检测，发现边线穿过非端点节点框即失败。
- 数据存储旁路校验：zip 的 validator 已放宽 `data_store` 不必继续通向结束节点。
- 15 个从 MD 进入的验收样例。

### zip 的流程图实现特点

zip 的流程图路线不是靠 Qwen 直接画图，而是把不稳定部分压到结构抽取：

1. Qwen 只抽取 `typed_graph_ir/v1`。
2. 本地 normalizer 做确定性字段规整，不生造业务节点。
3. 本地 validator 做 no-GT 结构校验。
4. Graphviz 只负责初始布局。
5. SVG postprocessor 负责端口、箭头、标签和节点避障的几何修正。
6. Geometry validator 拦截所有边线穿过非端点节点框的结果。

这条路线适合我们第一批“能稳定实现”的流程图家族：

- 系统功能逻辑流程图
- 算法流程图
- 状态转移图
- 页面流转交互图

## 建议更新方案

### 第一优先级：迁移流程图 Stage II

建议把 zip 的以下文件移植到当前 `dataset_build/flowchart/src/`：

- `flowchart_normalizer.py`
- `graphviz_renderer_registry.py`
- `graphviz_svg_postprocessor.py`
- `pipeline_v1_runner.py`

并新增/迁移入口：

- `scripts/run_pipeline_v1.py`
- 保留当前 `render_typed_graph_with_graphviz.py` 作为兼容入口，但内部必须调用 v1 runner，不能绕过 normalizer、SVG postprocessor 和几何校验。

迁移后流程图默认链路应变为：

```text
typed_graph_ir.json
-> normalize_typed_graph_ir
-> validate_without_ground_truth
-> graphviz_renderer_registry
-> diagram.dot
-> Graphviz SVG
-> graphviz_svg_postprocessor
-> validate_flowchart_svg_geometry
-> PNG
-> render_report.json
```

### 第二优先级：补验收数据

建议从 zip 导入：

```text
flowchart/data/two_stage_acceptance/*.md
```

当前 10 个 JSON mock 可以继续保留，但需要增加 “MD -> Qwen -> IR -> Stage II” 和 “IR -> Stage II dry-run” 两类验收。

### 第三优先级：增强 validator

当前 validator 与 zip 差异很小，但建议合入 zip 的 data store 规则：

- `data_store` 可以是旁路数据汇，不强制有 outgoing。
- `data_store` 不必能到达 end。

后续还应增加流程图专用几何检查：

- SVG 中节点 bounding box 是否重叠。
- edge label 是否落入节点框。
- edge path 是否出现非正交曲线。
- 箭头 polygon 是否被目标节点边框吞掉。
- 多条边是否完全同源同目标重复，双向关系是否应合并为一条双箭头。

### 第四优先级：不要整包覆盖

不要直接覆盖当前 `dataset_build/architecture` 或 `dataset_build/architecture flowchart`：

- zip 的架构图是 v2.7 历史快照，当前项目已经有后续安全检查、物理部署、接口拓扑、时序图、甘特图等改造。
- zip 的 `architecture_flowchart/` 目录名和当前 `architecture flowchart/` 不一致，且当前架构流程图已经吸收了更多空间原语、底部资源、泳道和 topology profile 规则。
- 正确方式是抽取算法思想和测试样例，不做目录级替换。

## 可直接使用的内容

建议优先使用：

- 流程图 Stage II runner 与 renderer registry。
- 流程图 SVG postprocessor。
- 流程图 15 个 two-stage acceptance MD。
- 流程图 README 中的技术方案描述，可合并到当前 README。

谨慎参考：

- 架构图 XML 连接路由、质量校验和测试目录。
- 架构图 connection-aware layout 思路。

暂不迁移：

- zip 的大量历史输出目录。
- zip 的旧 architecture pipeline 全量代码。
- zip 的已生成 PNG/SVG 结果。

## 下一步执行建议

1. 新增 `dataset_build/flowchart/src/flowchart_normalizer.py`、`graphviz_renderer_registry.py`、`graphviz_svg_postprocessor.py`、`pipeline_v1_runner.py`。
2. 新增 `dataset_build/flowchart/scripts/run_pipeline_v1.py`。
3. 合入 validator 的 `data_store` 旁路规则。
4. 导入 15 个 `data/two_stage_acceptance/*.md`。
5. 改造 `run_flowchart_mock_stress.py`，同时跑 JSON mock 和导入的 acceptance IR dry-run。
6. 生成 contact sheet，人工检查系统功能逻辑、算法流程、状态转移、页面流转四类代表图。
7. 只有人工截图确认后，再把新 runner 设为流程图默认入口。
