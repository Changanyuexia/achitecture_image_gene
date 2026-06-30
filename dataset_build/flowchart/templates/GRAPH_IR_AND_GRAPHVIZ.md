# 流程图 Graph IR 与 Graphviz 说明

流程图不让 Qwen 直接画图。Qwen 只把 MD 抽取成 typed graph IR，本地 validator 负责检查结构，Graphviz 只负责初始布局；SVG postprocessor 负责端口、折线、标签和节点避障；几何校验负责拦截边线穿过非端点节点框。

## 不泄漏原则

- Qwen prompt 只给通用 schema 和通用抽取规则。
- prompt 不写入任何目标样例的具体节点名、边名或期望链路。
- 没有 ground truth 的数据只用 checklist 校验，不用答案修正。
- 有 ground truth 时只做离线对比，不进入 Qwen prompt。

## typed graph IR

```json
{
  "schema_version": "typed_graph_ir/v1",
  "diagram_type": "系统/功能逻辑流程图",
  "visual_profile": "flowchart",
  "title": "图标题",
  "containers": [],
  "nodes": [
    {
      "id": "stable_snake_id",
      "kind": "start|end|process|decision|output|module|data|external|data_store",
      "label": "中文标签",
      "evidence": "MD 原文证据句",
      "data_objects": [],
      "visual_hint": ""
    }
  ],
  "edges": [
    {
      "id": "e1",
      "source": "node_id",
      "target": "node_id",
      "kind": "control_flow|branch|merge|data_flow|feedback",
      "label": "条件/数据流标签",
      "evidence": "MD 原文证据句"
    }
  ],
  "layout_constraints": {}
}
```

## renderer 与 Graphviz 分工

- renderer：把 typed graph IR 翻译成 DOT，决定节点形状、颜色、边样式、标签和 rank 约束。
- Graphviz：读取 DOT，根据约束自动计算节点坐标、层级、箭头路径、分支展开和汇聚收敛。
- SVG postprocessor：把初始路径规整为正交折线，按节点障碍物重选端口和外侧通道，避免边线穿过文本框/节点框。
- geometry validator：解析 SVG 节点框和边线段，任何边线穿过非端点节点框都判失败。

完整链路：

```text
MD -> Qwen typed_graph_ir.json -> deterministic validator
   -> Qwen JSON repair loop -> renderer DOT -> Graphviz SVG
   -> SVG postprocess -> geometry validation -> PNG
```

## validator checklist

- edge 端点是否存在。
- 是否有孤立节点。
- decision 是否有两个以上分支。
- merge 是否真的多输入。
- start 是否能到 end。
- evidence 是否来自 MD。
- dead-end 是否可解释。
- 分支标签是否来自原文或可由原文直接概括。

## 当前可直接运行的完整 MD 类型

- 跨职能泳道流程图。
- 系统/功能逻辑流程图。
- 交互时序图。
- 状态转移图。
- 外部接口通信图。
- 内部接口通信图。

DFD、算法流程图、数据结构图目前 MD 过短，只能标记为 `incomplete_md_needs_image_or_manual_gt`，不能作为 MD-only 自动抽取的通过样例。
