"""v2 抽取 prompt builder（spec §七）。

特性：
- 支持运行时 template 输入
- 按 enforcement 区分软/硬约束语气
- 默认只注入 framework_a，extended 模式才加 framework_b
- 不注入 GJB / 军参作等国军标编号（保留在 source_meta 维护文档）
- compatibility_note 不进 prompt（仅给维护者看）
"""
from __future__ import annotations

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from template_loader import TemplateConfig


def build_extraction_prompt_v2(
    *,
    markdown_text: str,
    template: "TemplateConfig",
    diagram_type_hint: str | None = None,
) -> str:
    """构造抽取 prompt。"""
    diagram_type = diagram_type_hint or template.diagram_type
    enforcement = template.enforcement

    # 骨架段：每层 name + focus + module_categories + extraction_hint
    # 注意：module_examples 故意不引用，避免 LLM 把具体模块名当兜底
    layers_lines = []
    for layer in template.skeleton.layers:
        focus = "、".join(layer.focus)
        categories = "、".join(layer.module_categories)
        layers_lines.append(
            f"- {layer.name}\n"
            f"  focus（该层涵盖的资源/能力类别）= {focus}\n"
            f"  模块类别（按以下类别从原文识别具体模块名，**不要把类别名当模块名抄进 items**）= {categories}\n"
            f"  抽取线索：{layer.extraction_hint}"
        )
    layers_block = "\n".join(layers_lines)

    # 四化段（按 principle_mode 选择是否带 framework_b）
    # selection_rule 是维护元信息（说明何时叠加 framework_b），不注入 LLM prompt
    principles_rendered = template.render_principles_for_prompt()
    principles_for_prompt = {
        k: v for k, v in principles_rendered.items() if k != "selection_rule"
    }
    principles_block = json.dumps(principles_for_prompt, ensure_ascii=False, indent=2)

    # 抽取指引
    guidelines_block = "\n".join(f"- {g}" for g in template.extraction_guidelines)

    # 软/硬约束语气
    if enforcement == "strict":
        enforcement_block = (
            "【强约束模式】调用方声明本文档严格遵循以下骨架，**必须**按下方层级抽取。"
            "原文未明确出现的层，若骨架定义存在，需基于'模块类别'推测但仍以原文为主；"
            "如完全无对应内容，留空 items=[]，不可生造。"
        )
    elif enforcement == "soft":
        enforcement_block = (
            "【软约束模式】下方骨架仅为**候选参考，不是目标答案**。"
            "只有当原文中出现对应层级的语义线索时，才按骨架归并；"
            "如原文明显不是该范式，按原文实际层级抽取，不强行套骨架。"
        )
    else:
        raise ValueError(f"unknown enforcement: {enforcement!r}; expected 'soft' or 'strict'")

    flex = template.skeleton.layer_flexibility
    flex_block = (
        f"层数基线：{flex.baseline_layer_count}；允许范围：{flex.allowed_range}\n"
        f"顺序规则：{flex.ordering_rule}\n"
        f"合并规则：{flex.merge_rule}"
    )

    return (
        "你是架构图结构抽取器。从输入文档抽取固定 JSON。只输出 JSON，不要 markdown，不要解释。\n\n"
        f"图类型：{diagram_type}\n\n"
        f"{enforcement_block}\n\n"
        f"## 领域参考骨架（{template.domain} / {diagram_type}）\n"
        f"{flex_block}\n\n"
        f"### 层级骨架\n{layers_block}\n\n"
        f"### 设计原则（principles）\n```json\n{principles_block}\n```\n\n"
        f"### 抽取指引\n{guidelines_block}\n\n"
        "## 输出要求\n"
        "1. 最外层 7 个字段：title (str) / diagram_type (str) / orientation (枚举str) / layout (dict) / layers (list) / connections (list) / design_principles (list)\n"
        "2. **orientation 必须是枚举值之一**：`\"vertical_layers\"`（垂直分层，layer 从上到下）/ `\"horizontal_layers\"`（水平分层，layer 从左到右）。**不要用** `\"top-down\"` / `\"horizontal\"` / `\"块状\"` 等自由文本。一般用 `\"vertical_layers\"`。\n"
        "3. **layout 必须是 dict（对象），含以下 5 个字段**：`{\"layer_order\": [], \"show_right_banner\": false, \"right_banner_text\": \"\", \"side_labels\": [], \"cross_layer_labels\": []}`。**禁止把 layout 写成字符串**（如 `\"layered\"` / `\"块状能力分区\"`）。没有具体信息时用空数组 / 空串 / false 占位。\n"
        "4. **layer 用 `name` 字段**（不是 `layer_name` / `name_zh`）；**section 用 `title` 字段**（不是 `section_name` / `section_title`）；**items 是字符串短标签数组**（不是 `components` / dict 数组）。\n"
        "5. layers 按文档顺序输出；不强行套骨架层数。每层 sections（功能分组）→ items（具体模块）两级。\n"
        "6. items 是短标签 ≤ 30 字，不写长句、不写描述句。\n"
        "7. connections 只抽取原文或“绘制要求”中明确要求展示的静态架构关系；没有明确静态关系则 connections=[]。\n"
        "8. connection 字段：id / source / target / relation_type / label / note。\n"
        "   - source 和 target 必须是 dict，**端点字段命名固定**（不允许写 `name` 或自创字段）：\n"
        "     - level=layer 时端点格式 `{\"level\": \"layer\", \"layer\": <layer name>}`\n"
        "     - level=section 时端点格式 `{\"level\": \"section\", \"layer\": <layer name>, \"section\": <section title>}`\n"
        "     - level=item 时端点格式 `{\"level\": \"item\", \"layer\": <layer name>, \"section\": <section title>, \"item\": <item label>}`\n"
        "   - 只允许 layer->layer、section->section 或 item->item，**不允许** layer/section/item 混连。\n"
        "9. connection 方向按静态依赖/调用/支撑/部署/包含等架构关系从 source 指向 target；label 是连线短备注，note 是可选说明，均不得生造。\n"
        "9a. 架构图不是流程图：禁止把业务步骤、先后顺序、开始/结束、判断分支、控制流、数据流、消息流、事件流、反馈、回流、闭环、循环等过程语义写入 connections。包含“流程/反馈”等字样的模块名可作为 item 保留，但不能因此生成流程连线。\n"
        "10. 四化抽到 design_principles，不塞入某层。\n"
        "11. 禁止生造模块；原文无内容则 items=[]。\n\n"
        "## 输入文档\n"
        f"{markdown_text}\n"
    )
