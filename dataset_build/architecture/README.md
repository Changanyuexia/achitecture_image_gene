# 架构图生成流程

架构图流程：

```text
MD -> architecture.json -> 本地规则校验 -> draw.io XML -> SVG/PNG
```

当前主入口是 `scripts/run_pipeline_v27.py`。Qwen 只负责从技术文档中抽取层级、section、模块、功能块、设计原则和明确要求展示的连接关系；本地代码负责校验结构、规整布局、选择 renderer、生成 draw.io XML，并检查渲染质量。禁止让模型直接输出 XML/SVG。

## 两段式架构设计

架构图当前采用明确的两段式链路：

```text
阶段 I：MD -> architecture.json
阶段 II：architecture.json -> draw.io XML / preview SVG / direct SVG
```

阶段 I 是语义抽取阶段，允许调用 LLM。该阶段只产出结构化 `architecture.json` 和抽取报告，不产出 XML/SVG。所有 schema 规整、结构校验、有限修复、布局友好化处理都在本地代码中完成，阶段产物写入 `stage1/`。

阶段 II 是确定性绘制阶段，不再调用 LLM。该阶段只读取阶段 I 的 `architecture.json`，通过 renderer registry 选择本地图形渲染器，生成 draw.io XML，并由本地工具转出预览 SVG。阶段产物写入 `stage2/`。

两段之间的正式契约只有 `stage1/architecture.json`。调试 renderer、连线、布局和样式时，应优先使用 `--dry-run-input` 从已有 JSON 切入阶段 II，避免重复调用模型。

## 支持类型

- `总体架构图`
- `功能架构图`
- `技术架构图`
- `数据架构图`
- `系统/模块/功能组成结构图` / `树型组成结构图`

## 目录结构

```text
architecture/
  data/
    {diagram_type}/
      *_test.md              # 真实测试 MD
      *_test_source.png|emf  # 真实测试原图
      *_mock*.md             # mock 测试 MD
  templates/
    {diagram_type}/
      *_template.md
      *_template.png
      *_template.xml
      *_template.json        # 如有，则为人工抽取模板结构
  src/pipeline_v27_runner.py     # 当前两段式主编排
  src/architecture_normalizer.py # JSON schema 形变和四化桥接
  src/xml_track_runner.py        # XML 轨落盘和 XML->SVG 预览
  src/xml_renderer_registry.py   # renderer 分发和连线注入入口
  src/architecture_pipeline.py   # legacy helper 集合，仍被部分 renderer 只读复用
  scripts/
  outputs/
    examples/
    architecture_tests/
```

`data/` 放测试输入，`templates/` 只放真实模板样例。模板用于抽象布局和视觉规则，不作为 Qwen 的答案。

## 技术方案

### 阶段 I：抽取 architecture JSON

1. `pipeline_v27_runner` 读取 `content.md`。
2. `template_loader` 加载领域模板；`extraction_prompt_v2` 生成抽取 prompt。
3. Qwen 输出 `architecture.json`，只包含结构语义，不包含 XML/SVG。
4. `architecture_normalizer` 做白名单内 schema 形变：补空 layout / connections、规整 orientation、展平 item dict、桥接总体架构图 `design_principles -> layout.cross_layer_labels`，并过滤流程/时序/反馈类 connection；总体架构图未抽到原则时，允许使用当前领域模板 `framework_a` 注入默认四化标签并记录 normalize action。
5. `architecture_schema_validator` 检查必填字段、层级结构、连线端点和 relation_type。
6. hard error 存在且是真 LLM 模式时，`repair_gate + repair_prompt_v2` 最多触发一轮修复。
7. `layout_regularizer` 做布局友好化规整，不生造 item。
8. 写出 `stage1/architecture.json` 和 `stage1/extraction_report.json`。

### 阶段 II：绘制 draw.io XML

1. `xml_track_runner` 读取阶段 I 的 JSON。
2. `xml_renderer_registry` 按 `diagram_type` 选择 renderer。
3. renderer 先画 layer、section、item 和右侧跨层标签。
4. `xml_connection_renderer.inject_connections_into_drawio_xml` 后置注入 `connections` 连线。
5. 写出 `stage2/xml/diagram.xml`。
6. `render_drawio_xml_to_svg.py` 转出 `stage2/xml/diagram.xml.preview.svg`，供人工看 XML 轨效果。
7. 写出 `stage2/xml/validation.json`。

## 模板规则

- 颜色按大类 / section 分配，同一大类内部保持统一色系。
- section 数量不是写死的，渲染器会根据数量调整列数、宽度和高度。
- 文本长度会影响卡片尺寸，避免标签越界。
- 真实模板 XML 的业务文字不会进入 prompt，只沉淀布局、颜色、边框、标题和间距规则。

## XML 连线规则（2026-05-25）

架构图 XML 轨支持从 `architecture.json.connections` 渲染连接关系，但连接仍属于 typed JSON IR，不允许让模型直接输出 XML/SVG。

- 触发条件：只有原文或“绘制要求”明确要求展示静态架构关系时才抽取；没有明确静态关系则 `connections=[]`。
- 支持范围：支持 `layer -> layer`、`section -> section` 和 `item -> item` 三类同级端点单向连接。
- 禁止范围：不支持 `section -> item` / `item -> section` 等混连；不支持业务步骤、先后顺序、开始/结束、判断分支、控制流、数据流、消息流、事件流、反馈、回流、闭环、循环等流程图语义。模块名中出现“流程/反馈”可作为 item 保留，但不能因此生成流程连线。
- 字段约定：每条连接包含 `id`、`source`、`target`、`relation_type`，可选 `label` / `note`；方向按静态依赖、调用、支撑、部署、包含等架构关系从 `source` 指向 `target`。
- 本地校验：`architecture_schema_validator` 会检查端点层级、端点存在性、自环和 `relation_type`。
- 渲染规则：XML 注入器把连接映射到已渲染 section/item cell，追加 draw.io `mxCell edge`。同一 section 内多条 item 到同一目标 section 的连接会折叠为 section 级连接，降低线条密度。
- 样式规则：所有线条为黑色正交折线；`依赖`、`支撑` 使用虚线，其余静态关系默认实线；连线备注使用透明背景并偏离线段，避免白底覆盖画布；连接箭头默认使用 `endSize=3` 的小箭头。
- 几何规则：连接点优先选择区块边中心，起终段必须垂直于所连接边；普通连接会尝试 source / target 上、下、左、右四边的笛卡尔积组合，生成直线、一折、两折和外侧 lane 候选，按“穿越内容惩罚 > 贴近内容惩罚 > 路径长度 > 折点数”评分，选择空白更多且路径更短的正交路径。
- 特化路由：跨多层连接优先走 layer 外侧 lane；相邻层 section 连接优先走 layer gap；相邻回连优先走 layer gap + 左侧内容 gutter；同层并行 item 连线保留独立 lane。已有特化路径不穿内容时优先保留，避免为了最短路径破坏连线可区分性。
- label 规则：连线备注使用透明背景，基于最终 polyline 的最长空白线段定位；水平段横排，竖向段单字竖排。跨层外侧 lane、layer gap 和 gutter 路径会优先把文字放在外侧或层间空白区域。

## 总体架构图四化桥接（2026-05-25）

总体架构图领域模板可能让 LLM 抽取 `design_principles`，例如“数字化、网络化、服务化、智能化”。XML renderer 实际消费的是 `layout.cross_layer_labels`，因此 normalizer 在两者之间做一次确定性桥接：

- 触发条件：`diagram_type == "总体架构图"`、`layout.cross_layer_labels` 为空、`design_principles` 已有可用原则名。
- 支持结构：平铺对象数组（`name` / `title` / `label`）、字符串数组，以及领域模板中的 `framework_a` 嵌套数组。
- 写入字段：`layout.cross_layer_labels`、`layout.show_right_banner=true`，并在 `right_banner_text` 为空时写入用顿号连接的原则名。
- 安全边界：优先搬运 LLM 已抽取的原则名；如果总体架构图完全没有抽到原则，允许使用当前领域模板 `framework_a` 的默认原则作为兜底，并写入 `stage1/extraction_report.json` 的 `inject_template_default_principles` normalize action。
- 与连线关系的关系：桥接不读取、不生成、不删除 `connections`。如果连线变少，优先检查 dry-run 输入的 `architecture.json.connections` 数量，以及查看的是 XML 轨预览还是 direct SVG 轨。

查看结果时注意双轨产物口径：

- `stage2/xml/diagram.xml` 是 draw.io XML 真产物。
- `stage2/xml/diagram.xml.preview.svg` 是 XML 轨预览，包含 XML 注入连线和右侧跨层标签。
- `stage2/svg/diagram.svg` 是 direct SVG 轨产物，不承诺包含 XML 轨注入的连接层。

离线 smoke case：

```bash
python3 dataset_build/architecture/scripts/run_pipeline_v27.py \
  --dry-run-input dataset_build/architecture/test_inputs/sample_xml_connections_case02_architecture.json \
  --diagram-type 总体架构图 \
  --style-id 总体架构图_default_v1 \
  --out-dir dataset_build/runs/v27_xml_connection_smoke \
  --run-name case02_connections_section_item_only \
  --no-gc
```

## 运行命令

运行当前 v2.7 架构图链路：

```bash
python3 dataset_build/architecture/scripts/run_pipeline_v27.py \
  dataset_build/architecture/data/总体架构图/总体架构图_mock01_六层指挥训练平台.md \
  --diagram-type 总体架构图 \
  --template-id military_overall_arch_v1 \
  --style-id 总体架构图_default_v1 \
  --out-dir dataset_build/runs/v27_real_smoke \
  --run-name overall_mock01 \
  --no-gc
```

dry-run 从已有 JSON 切入阶段 II：

```bash
python3 dataset_build/architecture/scripts/run_pipeline_v27.py \
  --dry-run-input dataset_build/runs/v50_small_arrow_layer_extend/overall_connection_case/stage1/architecture.json \
  --diagram-type 总体架构图 \
  --style-id 总体架构图_default_v1 \
  --out-dir dataset_build/runs/v27_dry_smoke \
  --run-name overall_connection_case \
  --no-gc
```

运行全部架构图测试：

```bash
python3 dataset_build/architecture/scripts/run_all_architecture_md.py \
  --data-dir dataset_build/architecture/data \
  --out-dir dataset_build/architecture/outputs/architecture_tests \
  --model qwen/qwen3.6-27b \
  --clean
```

校验输出：

```bash
python3 dataset_build/architecture/scripts/validate_render_quality.py \
  dataset_build/architecture/outputs/architecture_tests
```

当前 mock 测试结果：12 个 mock 样例结构校验通过，渲染质量 error 为 0；极端大图可能出现长宽比 warning，需要人工确认是否适合作为一张图展示。

---

## 历史 v2 入口（2026-05-20 工程化迭代）

`run_architecture_pipeline_v2.py` 是 v2.7 之前的泛化 / 健壮 / 模块化入口，当前主链路已切到 `run_pipeline_v27.py`。该入口仍可作历史对照或局部调试。差异与详细文档见 `dataset_build/CLAUDE.md §八`。核心变化：

- 领域词外置为 `profiles/*.json`（默认 `generic` 无任何业务词）
- 渲染分发改为 `RendererRegistry`（新图类型注册即用，不动 3390 行单文件）
- 引入 `layout_regularizer`：同 layer 内 section item 数向众数对齐 + 优先偶数（不生造 item）
- `openrouter_client.py` 加 timeout / retry / 指数 backoff / logging
- 全程 `logging.getLogger`，不再 `print()`
- 支持 `--dry-run-input` 离线测试

常用命令：

```bash
# v2 真链路
python3 dataset_build/architecture/scripts/run_architecture_pipeline_v2.py \
  dataset_build/architecture/data/总体架构图/总体架构图_mock01_六层指挥训练平台.md \
  --diagram-type 总体架构图 \
  --domain-profile generic \
  --out-dir dataset_build/architecture/outputs/v2_smoke \
  --run-name overall_mock01

# v2 dry-run（无 API key）
python3 dataset_build/architecture/scripts/run_architecture_pipeline_v2.py \
  --dry-run-input dataset_build/architecture/outputs/architecture_tests/总体架构图_mock01_六层指挥训练平台/architecture.json \
  --diagram-type 总体架构图 \
  --domain-profile generic \
  --out-dir dataset_build/architecture/outputs/v2_smoke

# 全套测试（33 cases）
cd dataset_build/architecture/tests && python3 -m unittest discover -p 'test_*.py'
```
