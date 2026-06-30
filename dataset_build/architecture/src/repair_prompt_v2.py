"""v2 修复 prompt builder（spec §七 step ⑤）。

特性：
- repair prompt 只携带 hard errors（不带 soft warnings）
- 仍传入 template，便于修复时保持骨架对齐
- 输出格式与 extraction 一致
"""
from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from template_loader import TemplateConfig


def build_repair_prompt_v2(
    *,
    markdown_text: str,
    current_json: dict[str, Any],
    hard_errors: list[dict],
    template: "TemplateConfig",
    diagram_type_hint: str | None = None,
) -> str:
    """构造修复 prompt，只携带 hard errors，不暴露 soft warnings。"""
    diagram_type = diagram_type_hint or template.diagram_type
    return (
        "你是架构图 JSON 修复器。只修复给定 JSON，不要重新自由生成。只输出 JSON。\n\n"
        f"图类型：{diagram_type}\n\n"
        f"## 必须修复的硬错（hard errors）\n```json\n{json.dumps(hard_errors, ensure_ascii=False, indent=2)}\n```\n\n"
        f"## 领域骨架参考\n"
        f"层级：{'、'.join(layer.name for layer in template.skeleton.layers)}\n"
        f"enforcement：{template.enforcement}\n\n"
        "## 修复规则\n"
        "1. 保持 title / diagram_type / orientation / layout / layers / connections / design_principles 顶层 schema\n"
        "2. 只用输入文档中出现的标签或当前 JSON 已有且文档支持的标签\n"
        "3. 修复层级坍缩：section.title 不能等于所属 layer.name；item 不能等于所属 section.title\n"
        "4. items 只保留短标签\n"
        "5. connections 只保留原文明确支持的静态架构关系；只允许 layer->layer、section->section 或 item->item，不允许 layer/section/item 混连；没有明确静态关系则 connections=[]\n"
        "6. 架构图不是流程图：必须删除业务步骤、先后顺序、开始/结束、判断分支、控制流、数据流、消息流、事件流、反馈、回流、闭环、循环等过程关系。模块名中出现“流程/反馈”可以保留为 item，但不能生成流程连线\n"
        "7. 不要改动已合理的层顺序和 section 顺序\n\n"
        f"## 当前 JSON\n```json\n{json.dumps(current_json, ensure_ascii=False, indent=2)}\n```\n\n"
        f"## 输入文档\n{markdown_text}\n"
    )
