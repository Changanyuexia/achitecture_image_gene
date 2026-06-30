"""architecture_normalizer：LLM 输出的确定性 schema 形变。

红线（spec §三 + §十 红线 18-20）：
1. 绝不生造 layer / section / item
2. 绝不读 markdown / 不调 LLM
3. 改 LLM 输出必须 emit 一条 normalize_action
4. 任何未在白名单的偏差保持原样
"""
from __future__ import annotations

import copy
import logging
from typing import Any

logger = logging.getLogger(__name__)

FLOW_RELATION_TYPES = {
    "flow",
    "process",
    "sequence",
    "control",
    "loop",
    "next",
    "then",
    "流程",
    "流程关系",
    "业务流程",
    "步骤",
    "顺序",
    "时序",
    "流转",
    "数据流",
    "控制流",
    "消息流",
    "事件流",
    "反馈",
    "回流",
    "闭环",
    "循环",
}
FLOW_RELATION_KEYWORDS = (
    "先",
    "然后",
    "之后",
    "随后",
    "最终",
    "开始",
    "结束",
    "步骤",
    "流程",
    "流转",
    "时序",
    "顺序",
    "控制流",
    "数据流",
    "消息流",
    "事件流",
    "反馈",
    "回流",
    "闭环",
    "循环",
)


def normalize(raw_architecture: dict) -> tuple[dict, list[dict]]:
    """对 LLM 输出做确定性 schema 形变。返回 (normalized, normalize_actions)。"""
    arch = copy.deepcopy(raw_architecture)
    actions: list[dict] = []

    # N1: layers[i].components → layers[i].sections (单 section 兜底)
    for li, layer in enumerate(arch.get("layers", []) or []):
        if (isinstance(layer, dict)
                and "components" in layer
                and "sections" not in layer
                and isinstance(layer["components"], list)):
            components = layer.pop("components")
            layer["sections"] = [{
                "title": "主要组件",
                "section_type": "default",
                "items": list(components),
            }]
            actions.append({
                "action": "convert_components_to_section",
                "location": f"layer[{li}]",
            })

    # N2: layers[i].items (一级展开) → layers[i].sections
    for li, layer in enumerate(arch.get("layers", []) or []):
        if (isinstance(layer, dict)
                and "items" in layer
                and "sections" not in layer
                and isinstance(layer["items"], list)):
            items = layer.pop("items")
            layer["sections"] = [{
                "title": "组件",
                "section_type": "default",
                "items": list(items),
            }]
            actions.append({
                "action": "wrap_items_to_section",
                "location": f"layer[{li}]",
            })

    # N3/N4: layout 字段保证为 dict shape
    empty_layout = {
        "layer_order": [],
        "show_right_banner": False,
        "right_banner_text": "",
        "side_labels": [],
        "cross_layer_labels": [],
    }
    if "layout" not in arch:
        arch["layout"] = dict(empty_layout)
        actions.append({"action": "inject_empty_layout", "location": "<root>"})
    elif isinstance(arch["layout"], str):
        original = arch["layout"]
        arch["layout"] = dict(empty_layout)
        actions.append({
            "action": "wrap_layout_string",
            "location": "<root>",
            "from": original,
        })

    # N5/N6: orientation 同义词映射
    _orient_map = {
        "top-down": "vertical_layers",
        "left-right": "horizontal_layers",
    }
    cur_orient = arch.get("orientation")
    if isinstance(cur_orient, str) and cur_orient in _orient_map:
        new_orient = _orient_map[cur_orient]
        arch["orientation"] = new_orient
        actions.append({
            "action": "normalize_orientation",
            "location": "<root>",
            "from": cur_orient,
            "to": new_orient,
        })

    # N7: design_principles 缺失补空数组
    if "design_principles" not in arch:
        arch["design_principles"] = []
        actions.append({"action": "inject_empty_principles", "location": "<root>"})

    # N10: 总体架构图的设计原则桥接到右侧跨层标签，供 XML renderer 可视化。
    # 只使用 LLM 已抽取的 design_principles，不从模板或 markdown 生造原则。
    layout = arch.get("layout")
    principle_labels = _extract_principle_labels(arch.get("design_principles"))
    if (
        arch.get("diagram_type") == "总体架构图"
        and isinstance(layout, dict)
        and principle_labels
        and not layout.get("cross_layer_labels")
    ):
        layout["cross_layer_labels"] = principle_labels
        layout["show_right_banner"] = True
        if not layout.get("right_banner_text"):
            layout["right_banner_text"] = "、".join(principle_labels)
        actions.append({
            "action": "bridge_design_principles_to_cross_layer_labels",
            "location": "layout.cross_layer_labels",
            "labels": principle_labels,
        })

    # N9: connections 缺失补空数组；连线语义只来自 LLM 抽取，不在 normalizer 生造。
    if "connections" not in arch:
        arch["connections"] = []
        actions.append({"action": "inject_empty_connections", "location": "<root>"})
    elif isinstance(arch.get("connections"), list):
        kept_connections = []
        for ci, connection in enumerate(arch["connections"]):
            if is_flow_semantic_connection(connection):
                actions.append({
                    "action": "drop_flow_semantic_connection",
                    "location": f"connections[{ci}]",
                    "id": connection.get("id") if isinstance(connection, dict) else None,
                    "relation_type": connection.get("relation_type") if isinstance(connection, dict) else None,
                })
                continue
            kept_connections.append(connection)
        arch["connections"] = kept_connections

    # N8: sections[].items 中 dict 项尝试展平到 str（取 name/title/label 任一）
    for li, layer in enumerate(arch.get("layers", []) or []):
        if not isinstance(layer, dict):
            continue
        for si, section in enumerate(layer.get("sections", []) or []):
            if not isinstance(section, dict):
                continue
            items = section.get("items")
            if not isinstance(items, list):
                continue
            new_items: list[Any] = []
            for ii, item in enumerate(items):
                if isinstance(item, dict):
                    label = item.get("name") or item.get("title") or item.get("label")
                    if isinstance(label, str):
                        new_items.append(label)
                        actions.append({
                            "action": "flatten_dict_item",
                            "location": f"layer[{li}].section[{si}].item[{ii}]",
                            "from_keys": list(item.keys()),
                        })
                    else:
                        new_items.append(item)  # 保留原 dict，让 schema_validator 报 hard
                else:
                    new_items.append(item)
            section["items"] = new_items

    return arch, actions


def filter_flow_semantic_connections(raw_connections: Any) -> list[Any]:
    """架构图只保留静态结构关系，过滤流程/时序/反馈类 connection。

    注意：只过滤 connections，不过滤 layer/section/item 标签。模块名里出现“流程”
    或“反馈”仍可能是合法架构组件，例如“流程编排”“反馈记录”。
    """
    if not isinstance(raw_connections, list):
        return []
    return [conn for conn in raw_connections if not is_flow_semantic_connection(conn)]


def is_flow_semantic_connection(connection: Any) -> bool:
    if not isinstance(connection, dict):
        return False

    relation_type = _normalize_relation_text(connection.get("relation_type"))
    if relation_type in FLOW_RELATION_TYPES:
        return True
    if relation_type.endswith("流") and relation_type not in {"主流", "流量"}:
        return True

    label_note = " ".join(
        _normalize_relation_text(connection.get(key))
        for key in ("label", "note")
        if connection.get(key) is not None
    )
    return any(keyword in label_note for keyword in FLOW_RELATION_KEYWORDS)


def _normalize_relation_text(value: Any) -> str:
    return str(value or "").strip().lower()


def _extract_principle_labels(raw_principles: Any) -> list[str]:
    if not isinstance(raw_principles, list):
        return []
    labels: list[str] = []
    for item in raw_principles:
        if isinstance(item, dict):
            nested = item.get("framework_a")
            if isinstance(nested, list):
                for nested_label in _extract_principle_labels(nested):
                    if nested_label not in labels:
                        labels.append(nested_label)
                continue
            value = item.get("name") or item.get("title") or item.get("label")
            label = str(value).strip() if value is not None else ""
        elif isinstance(item, str):
            label = item.strip()
        else:
            label = ""
        if not label or len(label) > 20:
            continue
        if label not in labels:
            labels.append(label)
    return labels
