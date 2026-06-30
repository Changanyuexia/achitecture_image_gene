"""draw.io XML edge / label cell 渲染 helper。

把 RoutedEdge + LabelCell 翻译为 mxCell + mxGeometry XML 节点。
"""
from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from typing import Any

logger = logging.getLogger(__name__)

DASHED_RELATION_TYPES = {"依赖", "支撑"}


def emit_edge_from_routed(
    root_elem: ET.Element,
    conn_id: str,
    source_id: str,
    target_id: str,
    routed,
    connection: dict[str, Any],
    *,
    strict_waypoints: bool = False,
    compact_arrow: bool = False,
) -> ET.Element:
    """按 RoutedEdge 渲染一条 edge（含 waypoints）。label 改由独立 mxCell 渲染。

    strict_waypoints=True：edge 走 `edgeStyle=none`，drawio CLI 严格按 mxPoint 折线。
      cross_layer 必须用这个模式，否则 orthogonalEdgeStyle 在两条 edge 同 source/target
      时会把 lane waypoints 归一化为同一条路径，视觉上重合（spec §4.4 lane 区分失效）。
    strict_waypoints=False（默认）：orthogonalEdgeStyle 自动走最短直角。
      adjacent / same_layer 用这个模式，端点不冲突，自动 routing 足够。
    """
    if strict_waypoints:
        style_parts = [
            "edgeStyle=none",
            "rounded=0",
            "html=1",
            "endArrow=block",
            "endFill=1",
            "endSize=3",
            "strokeWidth=1.4",
            "strokeColor=#000000",
            f"exitX={routed.exit_x}",
            f"exitY={routed.exit_y}",
            "exitDx=0",
            "exitDy=0",
            f"entryX={routed.entry_x}",
            f"entryY={routed.entry_y}",
            "entryDx=0",
            "entryDy=0",
        ]
    else:
        style_parts = [
            "edgeStyle=orthogonalEdgeStyle",
            "rounded=1",
            "orthogonalLoop=1",
            "jettySize=auto",
            "html=1",
            "endArrow=block",
            "endFill=1",
            "endSize=3",
            "strokeWidth=1.4",
            "strokeColor=#000000",
            f"exitX={routed.exit_x}",
            f"exitY={routed.exit_y}",
            "exitDx=0",
            "exitDy=0",
            f"entryX={routed.entry_x}",
            f"entryY={routed.entry_y}",
            "entryDx=0",
            "entryDy=0",
        ]
    relation_type = str(connection.get("relation_type", "") or "").strip()
    if relation_type in DASHED_RELATION_TYPES:
        style_parts.append("dashed=1")
    edge = ET.SubElement(
        root_elem,
        "mxCell",
        id=conn_id,
        value="",
        style=";".join(style_parts) + ";",
        parent="1",
        source=source_id,
        target=target_id,
        edge="1",
    )
    geom = ET.SubElement(edge, "mxGeometry", relative="1", **{"as": "geometry"})
    # 仅 strict_waypoints 模式落 mxPoint：自定义 SVG 转换器现在会优先消费它跳过自动正交，
    # 若在 adjacent / same_layer 也落 mxPoint，3 点折线会被画成斜线而非正交折线（回归）。
    if routed.waypoints and strict_waypoints:
        array = ET.SubElement(geom, "Array", **{"as": "points"})
        for x, y in routed.waypoints:
            ET.SubElement(array, "mxPoint", x=str(x), y=str(y))
    return edge


def emit_label_cell(root_elem: ET.Element, label_cell) -> ET.Element:
    """渲染独立 mxCell label 节点（无填充、无边框，避免白底覆盖画布）。

    fillColor=none：SVG converter 会画 rect 但 fill="none" 透明，画布连线段不被遮挡。
    """
    font_size = getattr(label_cell, "font_size", None)
    if font_size is None:
        font_size = 12 if getattr(label_cell, "orientation", "") == "horizontal" else 11
    style = (
        "text;html=1;align=center;verticalAlign=middle;"
        f"fontSize={font_size};fillColor=none;strokeColor=none;"
    )
    cell = ET.SubElement(
        root_elem,
        "mxCell",
        id=label_cell.cell_id,
        value=label_cell.value,
        style=style,
        vertex="1",
        parent="1",
    )
    ET.SubElement(
        cell,
        "mxGeometry",
        x=str(label_cell.x_center - label_cell.width / 2),
        y=str(label_cell.y_center - label_cell.height / 2),
        width=str(label_cell.width),
        height=str(label_cell.height),
        **{"as": "geometry"},
    )
    return cell


def anchor_coord(cell, anchor_x: str, anchor_y: str) -> tuple[float, float]:
    """把 exit_x/exit_y 字符串映射到 cell 实际坐标。"""
    fx, fy = float(anchor_x), float(anchor_y)
    return (cell.x + cell.width * fx, cell.y + cell.height * fy)


def compute_layout_box(cells) -> dict[str, float]:
    """计算所有 cell 的 X 包围盒，供 cross_layer lane X 偏移计算。"""
    if not cells:
        return {"max_right_edge": 0.0, "min_left_edge": 0.0}
    return {
        "max_right_edge": max(c.x + c.width for c in cells),
        "min_left_edge": min(c.x for c in cells),
    }
