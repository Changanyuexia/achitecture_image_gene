# Diagram Work Handoff

## Diagram Families

### 1. Architecture diagrams

Directory: `dataset_build/architecture`

Purpose: template-style architecture diagrams rendered as draw.io XML/SVG/PNG.

Current supported examples:

- 总体架构图
- 功能架构图
- 技术架构图
- 数据架构图
- 树型组成结构图

Pipeline:

```text
Markdown -> architecture.json -> validator -> draw.io XML -> SVG/PNG
```

### 2. Flowcharts

Directory: `dataset_build/flowchart`

Purpose: pure flow/control/state/page-flow diagrams where the main object is a typed graph.

First-batch target:

- 系统功能逻辑流程图
- 算法流程图
- 状态转移图
- 页面流转交互图

Pipeline:

```text
Markdown -> typed_graph_ir -> validator -> Graphviz DOT -> SVG/PNG
```

### 3. Architecture flowcharts

Directory: `dataset_build/architecture flowchart`

Purpose: hybrid diagrams that combine module/lane/container partitions with flow/data edges.

First-batch target:

- 数据流程图 / DFD
- 跨职能泳道流程图
- compound / 模块分组流程图

Pipeline:

```text
Markdown / JSON IR -> architecture_flowchart_ir -> geometry-aware SVG renderer -> XML/SVG validation -> PNG
```

Notes:

- Internal edges are solid.
- Cross-module edges are dashed.
- Duplicate node-pair edges should be merged before routing.
- Bidirectional node-pair relations should become one edge with two arrowheads.
- Route by ports/channels/orthogonal paths, not arbitrary center lines.
- Validate rendered SVG geometry before accepting output.

### 4. UML sequence diagrams

Directory: `dataset_build/uml sequence`

Purpose: sequence/interaction diagrams with participants and lifelines.

Pipeline:

```text
Markdown / JSON IR -> participants + ordered messages -> lifeline SVG/PNG
```

Do not render sequence diagrams as swimlanes.

### 5. Interface communication topology

Directory: `dataset_build/architecture flowchart/scripts/render_internal_interface_topology.py`

Purpose: black-and-white topology profile for internal/external communication interface diagrams.

This should not be implemented as a recolored architecture flowchart. It needs topology-specific layout and routing rules.

## Spatial Primitive Direction

Use spatial primitives as the shared design model:

- `Hierarchy`: layered architecture, composition tree, organization chart, WBS.
- `Sequence`: logic flow, algorithm flow, state transition, swimlane, sequence, DFD.
- `Connection`: internal/external interface topology, deployment, concept/topology diagrams.
- `Structure`: ER diagram, UML class diagram, data structure diagram.
- `Time`: Gantt, roadmap, milestone timeline.

The LLM/agent should not directly generate pixel coordinates or raw SVG paths. It should produce structured JSON and semantic plans. Deterministic tools should enforce layout, routing, validation, and XML/SVG output.

## Implementation Priority

First batch:

1. Flowchart family: 系统功能逻辑流程图, 算法流程图, 状态转移图, 页面流转交互图.
2. Architecture flowchart family: DFD, 跨职能泳道, compound 模块分组.
3. UML sequence diagrams under `dataset_build/uml sequence`.
4. Internal/external interface topology as a separate black-and-white topology profile.

Second batch:

1. Structure family: ER 图, UML 类图, 数据结构图.
2. Hierarchy/tree family: 组织架构, WBS.
3. Time family: 甘特图, 路线图.

## Recommended Validation Loop

1. Extract JSON from Markdown.
2. Validate JSON schema, edge endpoints, duplicate labels, evidence grounding.
3. Render deterministic XML/SVG/PNG.
4. Validate geometry:
   - node overlap
   - text overflow
   - edge through node
   - edge overlaps container border
   - duplicate line
   - overlapping edge segment
   - non-orthogonal segment
   - port congestion
5. Inspect PNG manually or with multimodal review.
6. Fix generic renderer/extraction rules only. Do not special-case real node names.
