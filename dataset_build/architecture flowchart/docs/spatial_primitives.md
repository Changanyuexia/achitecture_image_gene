# 架构流程图空间原语与约束模型

## 当前问题归因

### 1. 箭头看起来逆向

SVG 的箭头方向由 polyline 的最后两个点决定：`marker-end` 永远画在路径终点。因此只要 JSON 中 `source -> target` 的语义是“控制节点指向核心节点”，而控制节点位于核心节点下方，箭头就会向上指向核心节点底部。这不是 SVG 反了，而是边语义和阅读习惯冲突。

处理规则：

- 如果语义是“控制输入到核心”，允许箭头从下往上进入核心节点，但必须用控制色区分。
- 如果真实语义是“核心下发到控制动作”，则 JSON 方向必须改成核心节点到控制节点。
- 渲染层不能偷偷反转箭头，只能根据 edge intent 选择更合适的端口和线型。

### 2. 蓝线看起来重复

当前去重只处理完全相同的 `(source, target, kind)` 和可合并的双向边；不会处理“几何上贴得很近但语义不同”的边。例如：

- `推演引擎核心 -> 终止与归档`
- `倍速/跳转 -> 推演引擎核心`
- `暂停/继续 -> 推演引擎核心`

这些不是重复关系，但如果都用蓝色实线、相近端口、相近通道，就会被误读成重复线。

处理规则：

- exact duplicate：相同 source、target、kind 才删除。
- semantic duplicate：同一 source/target、不同 label/kind 可合并为一条多语义边。
- visual duplicate：不同语义但几何重合，不删除，必须换端口、换颜色、换通道或换线型。

## 空间原语

### Rect

表示节点、泳道、compound group、外部资源、标题条。

字段：

- `x, y, w, h`
- `kind`: `node | lane | group | external | bus | label`
- `semantic_role`: `process | control | data_store | capability_domain | boundary_target`

约束：

- 节点不能与节点重叠。
- 边不能穿过节点 Rect。
- 跨模块边不能贴着泳道边框走。
- group label 是障碍物，但 group 背景不是普通节点障碍物。

### Port

表示边可以连接的位置。

字段：

- `owner_id`
- `side`: `top | right | bottom | left`
- `axis`
- `direction`: `in | out`
- `capacity`
- `occupied_index`

约束：

- 同一 side 上多个端口必须满足最小间距。
- 入端口和出端口不能默认共点。
- 能中心对中心时优先中心对中心。
- 如果中心路径过长或穿障碍，再切换到最近端口。

### EdgeIntent

表示边的语义，而不是画法。

字段：

- `kind`: `flow | control | data | feedback | cross_container`
- `source_scope`: `node | group | lane | external`
- `target_scope`: `node | group | lane | external`
- `boundary_mode`: `none | source_boundary | target_boundary`

约束：

- `flow`: 模块内默认蓝色，优先短直路径。
- `control`: 橙色，不与普通 flow 合并。
- `data`: 青色，可使用数据端口或数据存储端口。
- `feedback`: 紫色虚线，优先走外侧或底部通道。
- `cross_container`: 紫色虚线，必须走模块间 gap，不贴边框。

### Segment

表示正交路径的一段水平或垂直线。

字段：

- `start`
- `end`
- `orientation`: `H | V`
- `owner_edge`
- `channel_id`

约束：

- 不穿节点。
- 不压边框。
- 尽量不和其他 Segment 共线重叠。
- 如果交叉不可避免，保护短直线，让长折线换通道。

### Channel

表示可复用的走线路径，例如泳道间 gap、group 内部水平通道、底部反馈通道。

字段：

- `orientation`
- `axis`
- `range`
- `scope`: `lane_gap | group_inner | module_inner | bottom_bus`
- `capacity`

约束：

- 跨模块边优先使用 lane gap channel。
- group 内部边优先使用 group_inner channel。
- feedback 优先使用外侧或底部 channel。
- 同方向相近线段要分配不同 channel，不能自然叠在一起。

### Obstacle

表示路由必须避开的几何对象。

来源：

- 节点 Rect
- group label Rect
- lane border safety band
- 已经确认要保护的短直线 Segment

约束：

- route candidate 穿 Obstacle 得高惩罚。
- route candidate 靠 Obstacle 太近得中惩罚。

## 路由流程

1. 读取 IR，先做语义去重。
2. 根据 `EdgeIntent` 判断 source/target 是节点还是 group boundary。
3. 根据 Rect 相对位置生成候选 PortPair。
4. 使用端口容量分配，拆开同侧多入/多出端口。
5. 为 PortPair 生成候选正交路径。
6. 用 route cost 评分：
   - 长度
   - 折点数
   - 穿节点惩罚
   - 贴边框惩罚
   - 线段交叉惩罚
   - 共线重叠惩罚
   - 逆阅读方向惩罚
7. 选择路径后，把 Segment 注册到空间索引。
8. 后续边路由时避让已注册 Segment。

## 需要补齐的函数层

### 已有但需要升级

- `preferred_sides`: 从简单 dx/dy 判断升级为 PortPair 候选生成。
- `build_port_allocator`: 从端口排序升级为端口容量模型。
- `route_orthogonal_points`: 从局部候选升级为全局空间索引评分。
- `route_cost`: 加入 edge-edge crossing 和 overlap penalty。
- `merge_cross_module_edges`: 拆成 semantic merge 与 visual routing 两层。

### 新增建议

- `build_spatial_index(rects, placed_segments)`
- `candidate_port_pairs(edge_intent, source_rect, target_rect)`
- `score_port_pair(...)`
- `candidate_orthogonal_routes(port_pair, channels)`
- `segment_crossing_penalty(route, placed_segments)`
- `segment_overlap_penalty(route, placed_segments)`
- `register_route_segments(edge_id, route)`

## 边界对象规则

compound group 不是默认连接目标。只有满足以下条件才连接虚线边框：

- edge 显式声明 `route.target_boundary=true` 或 `route.source_boundary=true`
- 或 JSON 中 target/source 本身就是 group id

否则，即使目标节点在 group 内，也必须连接真实节点，不能自动改连 group 外框。
