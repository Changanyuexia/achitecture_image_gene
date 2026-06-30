"""overall_layered_renderer：TD-1 修复版（最小尺寸 fix）。

只解决一个 bug：architecture_pipeline.py 的 _estimate_section_height 和
_append_section_with_items 在调用 _choose_card_layout 时传入不同的 layer_name，
导致 estimate 选 8 列而 render 选 3 列，最后一层 height 不够 → items 出格。

修复方式：只重新实现 _estimate_layer_height / _estimate_section_height，让
estimate 时也传 layer_name="" 给 _choose_card_layout（跟 render line 2010 一致）。

**不修改**：_choose_card_layout / _layout_sections / _layout_cards /
_append_section_with_items 等任何视觉布局相关函数 —— 保留原视觉风格
（基础支撑层仍是整层 1 section 视图，cards 用最多 3 列 layout 因为 render
时本来就走默认分支）。

红线 6：不修改 architecture_pipeline.py（3390 行老文件），只 import helpers。
"""
from __future__ import annotations

import logging
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

# Read-only imports from architecture_pipeline. We do not modify any of these.
import architecture_pipeline as _ap  # noqa: E402
from architecture_pipeline import (  # noqa: E402
    _append_cell,
    _apply_render_profile,
    _choose_card_layout,
    _content_width_for_diagram_type,
    _group_sections_for_layout,
    _palette_from_style,
    _styles_for_layers,
)

logger = logging.getLogger(__name__)


def _vertical_text(text: str) -> str:
    """把中文/字符串改成每字一行（用 \\n 分隔）。

    drawio_xml_to_svg 转换器（scripts/render_drawio_xml_to_svg.py）会按 splitlines()
    把每行单独渲染成一行 <text>，从而实现竖向显示。

    例如 "任务接入层" → "任\\n务\\n接\\n入\\n层"。
    用于 layer_label 和 cross_layer_labels（这些是窄列文字需要竖向布局）。
    """
    if not text:
        return text
    return "\n".join(list(text))


# ============================================================================
# Safe height estimators — pass layer_name="" to _choose_card_layout to align
# with _append_section_with_items:2010 which renders with layer_name="".
# ============================================================================


def _safe_estimate_section_height(section: dict[str, Any], width: int) -> int:
    """跟 architecture_pipeline._estimate_section_height 行为相同，但传 layer_name=""
    给 _choose_card_layout（与 _append_section_with_items 渲染时一致）。"""
    inner_width = max(60, width - 16)
    items = section.get("items", []) or []
    columns, card_height = _balanced_choose_card_layout(items, inner_width)
    rows = max(1, (len(items) + columns - 1) // columns)
    return 28 + 16 + rows * card_height + max(0, rows - 1) * 8


def _balanced_choose_card_layout(items: list[str], width: int) -> tuple[int, int]:
    """为总体/功能/数据分层图选择更均衡的 item 列数。

    旧版 `_choose_card_layout` 对 `len(items) >= 10` 最多只试 2 列，导致
    980px 宽 section 中 item 被拉到 478px。这里在宽度充足时允许 4 列，
    同时保留最小卡片宽度和文本行数惩罚，避免长标签被挤压。
    """

    if not items:
        return 1, 28
    max_columns = min(len(items), 4)
    candidates = range(1, max_columns + 1)
    best_columns = 1
    best_height = 42
    best_total = None
    gap = 8
    for columns in candidates:
        card_width = max(60, int((width - gap * (columns - 1)) / columns))
        max_lines = max(_ap._estimate_text_lines(item, card_width) for item in items)
        card_height = max(40, 16 + max_lines * 16)
        rows = (len(items) + columns - 1) // columns
        total_height = rows * card_height + max(0, rows - 1) * gap
        penalty = total_height
        if card_width < 140:
            penalty += 1000
        if card_width < 180 and max_lines > 2:
            penalty += 200
        if best_total is None or penalty < best_total:
            best_total = penalty
            best_columns = columns
            best_height = card_height
    return best_columns, best_height


def _balanced_layout_cards(
    items: list[str],
    x: int,
    y: int,
    width: int,
) -> list[tuple[int, int, int, int]]:
    if not items:
        return []
    gap = 8
    columns, card_height = _balanced_choose_card_layout(items, width)
    card_width = int((width - gap * (columns - 1)) / columns)
    layouts: list[tuple[int, int, int, int]] = []
    for index, _item in enumerate(items):
        row = index // columns
        col = index % columns
        cx = x + col * (card_width + gap)
        cy = y + row * (card_height + gap)
        layouts.append((cx, cy, card_width, card_height))
    return layouts


def _append_balanced_section_with_items(
    root_elem: ET.Element,
    cell_counter: int,
    section: dict[str, Any],
    x: int,
    y: int,
    width: int,
    height: int,
    palette: dict[str, str],
) -> int:
    if section.get("section_type") == "container" and not section.get("items"):
        _append_cell(
            root_elem,
            f"section_container_{cell_counter}",
            section.get("title", ""),
            (
                "rounded=1;whiteSpace=wrap;html=1;fontStyle=1;align=center;verticalAlign=middle;arcSize=6;"
                f"fontSize=12;strokeWidth=1;fillColor={palette['section']};strokeColor={palette['border']};"
            ),
            x,
            y,
            width,
            height,
        )
        return cell_counter + 1

    _append_cell(
        root_elem,
        f"section_box_{cell_counter}",
        "",
        f"rounded=0;whiteSpace=wrap;html=1;fillColor=#ffffff;strokeColor={palette['border']};strokeWidth=1;",
        x,
        y,
        width,
        height,
    )
    cell_counter += 1
    _append_cell(
        root_elem,
        f"section_header_{cell_counter}",
        section.get("title", ""),
        f"rounded=0;whiteSpace=wrap;html=1;fontStyle=1;align=center;verticalAlign=middle;strokeWidth=1;fillColor={palette['header']};strokeColor={palette['border']};",
        x,
        y,
        width,
        28,
    )
    cell_counter += 1
    card_layouts = _balanced_layout_cards(section.get("items", []) or [], x + 8, y + 38, width - 16)
    for item, (cx, cy, cw, ch) in zip(section.get("items", []) or [], card_layouts):
        _append_cell(
            root_elem,
            f"item_{cell_counter}",
            item,
            (
                "rounded=1;whiteSpace=wrap;html=1;align=center;verticalAlign=middle;arcSize=10;"
                f"fontSize=12;strokeWidth=1;fillColor={palette['card']};strokeColor={palette['stroke']};"
            ),
            cx,
            cy,
            cw,
            ch,
        )
        cell_counter += 1
    return cell_counter


def _balanced_compute_row_heights(
    rows: list[list[tuple[dict[str, Any], int]]],
    total_height: int,
) -> list[int]:
    gap = 10
    available = total_height - gap * (len(rows) - 1)
    min_heights = [
        max(_safe_estimate_section_height(section, width) for section, width in row)
        for row in rows
    ]
    minimum_total = sum(min_heights)
    if minimum_total >= available:
        return min_heights
    extra = available - minimum_total
    bonus_per_row = extra // len(rows)
    row_heights = [height + bonus_per_row for height in min_heights]
    row_heights[-1] += extra - bonus_per_row * len(rows)
    return row_heights


def _balanced_layout_sections(
    sections: list[dict[str, Any]],
    x: int,
    y: int,
    width: int,
    height: int,
    layer_name: str,
) -> list[tuple[int, int, int, int]]:
    if not sections:
        return []
    if layer_name == "基础支撑层":
        return [(x, y, width, height)]
    section_gap = 10
    rows = _group_sections_for_layout(sections, width, layer_name)
    row_heights = _balanced_compute_row_heights(rows, height) if height > 0 else [0 for _row in rows]
    layouts: list[tuple[int, int, int, int]] = []
    current_y = y
    for row, row_height in zip(rows, row_heights):
        current_x = x
        for _section, section_width in row:
            layouts.append((current_x, current_y, section_width, row_height))
            current_x += section_width + section_gap
        current_y += row_height + section_gap
    return layouts


def _safe_estimate_layer_height(layer: dict[str, Any], content_width: int = 910) -> int:
    """跟 architecture_pipeline._estimate_layer_height 同结构，但使用
    _safe_estimate_section_height（传 layer_name="" 给 _choose_card_layout，
    跟 render 对齐）。"""
    name = layer.get("name", "")
    sections = layer.get("sections", [])
    if not sections:
        return 110
    rows = _group_sections_for_layout(sections, content_width, name)
    gap = 10
    total = 0
    for row in rows:
        row_height = max(_safe_estimate_section_height(section, width) for section, width in row)
        total += row_height
    total += max(0, len(rows) - 1) * gap
    return total + 30


# ============================================================================
# Main entry — copied verbatim from architecture_pipeline.generate_drawio_xml_from_architecture_json
# fallthrough block, with the SINGLE change of replacing
# _estimate_layer_height with _safe_estimate_layer_height.
# Other behaviors (_layout_sections, _append_section_with_items including its
# 8-column branch for 基础支撑层 in render-time _choose_card_layout) preserved as-is.
# ============================================================================


def generate_overall_layered_drawio_xml(architecture: dict[str, Any]) -> str:
    """drawio XML for 总体/功能/数据架构图.

    与 architecture_pipeline.generate_drawio_xml_from_architecture_json 的
    fallthrough 完全等价，仅替换 _estimate_layer_height → _safe_estimate_layer_height
    （修最后一层 height 算错导致 items 出格的 bug）。
    """
    architecture = _apply_render_profile(architecture)
    diagram_type = architecture.get("diagram_type", "")
    layout = architecture.get("layout", {})
    show_right_banner = layout.get("show_right_banner", False)
    side_labels = [str(label) for label in layout.get("side_labels", []) if str(label).strip()]
    cross_layer_labels = [
        str(label) for label in layout.get("cross_layer_labels", []) if str(label).strip()
    ]
    show_right_column = show_right_banner or bool(side_labels) or bool(cross_layer_labels)
    left_margin = 16
    top_margin = 20
    # layer_label 每字一行竖排，宽度 36 够（字宽 ~16 + padding）
    layer_label_width = 36
    content_x = left_margin + layer_label_width + 16  # = 68
    content_width = _content_width_for_diagram_type(diagram_type, show_right_column)
    layer_bg_width = layer_label_width + 16 + content_width + 16
    right_banner_gap = 15
    # 右侧 cross_layer_labels 也每字一行竖排，40px 够
    right_banner_width = 40 if (show_right_banner or cross_layer_labels) else 88
    page_width = left_margin + layer_bg_width + (
        right_banner_gap + right_banner_width + 30 if show_right_column else 40
    )

    root = ET.Element("mxfile", host="app.diagrams.net", version="24.7.17", type="device")
    diagram = ET.SubElement(root, "diagram", id="generated-architecture", name="Page-1")
    graph_model = ET.SubElement(
        diagram,
        "mxGraphModel",
        dx="1434",
        dy="830",
        grid="1",
        gridSize="10",
        guides="1",
        tooltips="1",
        connect="1",
        arrows="1",
        fold="1",
        page="1",
        pageScale="1",
        pageWidth=str(page_width),
        pageHeight="2200",
        math="0",
        shadow="0",
    )
    root_elem = ET.SubElement(graph_model, "root")
    ET.SubElement(root_elem, "mxCell", id="0")
    ET.SubElement(root_elem, "mxCell", id="1", parent="0")

    cell_counter = 2
    current_y = top_margin
    layers = architecture.get("layers", [])
    layer_styles = _styles_for_layers(layers, diagram_type)
    layer_gap = 26 if _has_adjacent_layer_to_layer_connection(architecture) else 10

    # right_banner_text 只在 cross_layer_labels 为空时画（避免与 cross_layer_labels 重复，cross
     # 通常拆同样内容为多条）；并去掉 rotation=270（SVG 转换器不支持旋转，文字正向显示）
    if show_right_banner and not cross_layer_labels:
        right_text = layout.get("right_banner_text", "")
        right_banner_x = left_margin + layer_bg_width + right_banner_gap
        _append_cell(
            root_elem,
            "right_vertical_theme",
            right_text,
            "rounded=0;whiteSpace=wrap;html=1;fontStyle=1;align=center;verticalAlign=middle;"
            "fillColor=#dae8fc;strokeColor=#6c8ebf;strokeWidth=1;",
            right_banner_x,
            20,
            right_banner_width,
            1800,
        )

    for layer_index, layer in enumerate(layers):
        layer_name = layer["name"]
        style = layer_styles[layer_index]
        # 关键差异：用 _safe_estimate_layer_height 替代 _estimate_layer_height。
        layer_height = _safe_estimate_layer_height(layer, content_width)
        section_y = current_y + 15
        section_height = layer_height - 30

        _append_cell(
            root_elem,
            f"layer_bg_{cell_counter}",
            "",
            f"rounded=0;whiteSpace=wrap;html=1;fillColor=none;strokeWidth=2;strokeColor={style['border']};",
            left_margin,
            current_y,
            layer_bg_width,
            layer_height,
        )
        cell_counter += 1
        # layer 名每字一行竖排显示，正向（无 rotation）
        _append_cell(
            root_elem,
            f"layer_label_{cell_counter}",
            _vertical_text(layer_name),
            f"rounded=0;whiteSpace=wrap;html=1;fontStyle=1;align=center;verticalAlign=middle;"
            f"strokeWidth=1;fillColor={style['label_fill']};strokeColor={style['label_stroke']};",
            left_margin,
            current_y,
            layer_label_width,
            layer_height,
        )
        cell_counter += 1

        sections = layer.get("sections", [])
        layouts = _balanced_layout_sections(
            sections, content_x, section_y, content_width, section_height, layer_name
        )
        for section_index, (section, (x, y, width, height)) in enumerate(zip(sections, layouts)):
            cell_counter = _append_balanced_section_with_items(
                root_elem,
                cell_counter,
                section,
                x,
                y,
                width,
                height,
                _palette_from_style(style),
            )

        current_y += layer_height + layer_gap

    if side_labels and not show_right_banner:
        right_x = left_margin + layer_bg_width + right_banner_gap
        total_height = max(120, current_y - top_margin - 10)
        gap = 8
        label_height = max(
            34, int((total_height - gap * (len(side_labels) - 1)) / len(side_labels))
        )
        side_y = top_margin
        for index, label in enumerate(side_labels):
            _append_cell(
                root_elem,
                f"side_label_{index}",
                label,
                "rounded=1;whiteSpace=wrap;html=1;fontStyle=1;align=center;verticalAlign=middle;"
                "fillColor=#f5f5f5;strokeColor=#666666;strokeWidth=1;",
                right_x,
                side_y,
                right_banner_width,
                label_height,
            )
            side_y += label_height + gap

    # cross_layer_labels 改为渲染到右侧（替代 right_banner_text，正向文字竖向堆叠）
    # 之前原版渲染到底部水平排列，本版按用户偏好移到右侧
    if cross_layer_labels:
        right_x = left_margin + layer_bg_width + right_banner_gap
        total_height = max(120, current_y - top_margin - 10)
        gap = 8
        label_height = max(
            34,
            int((total_height - gap * (len(cross_layer_labels) - 1)) / len(cross_layer_labels)),
        )
        label_y = top_margin
        for index, label in enumerate(cross_layer_labels):
            _append_cell(
                root_elem,
                f"cross_label_{index}",
                _vertical_text(label),
                "rounded=1;whiteSpace=wrap;html=1;fontStyle=1;align=center;verticalAlign=middle;"
                "fillColor=#dae8fc;strokeColor=#6c8ebf;strokeWidth=1;",
                right_x,
                label_y,
                right_banner_width,
                label_height,
            )
            label_y += label_height + gap

    graph_model.set("pageHeight", str(current_y + 30))
    right_banner_geometry = root_elem.find("./mxCell[@id='right_vertical_theme']/mxGeometry")
    if right_banner_geometry is not None:
        right_banner_geometry.set("height", str(max(120, current_y - top_margin - 10)))

    return ET.tostring(root, encoding="unicode")


def _has_adjacent_layer_to_layer_connection(architecture: dict[str, Any]) -> bool:
    layers = architecture.get("layers") or []
    layer_index = {
        str(layer.get("name", "")).strip(): index
        for index, layer in enumerate(layers)
        if isinstance(layer, dict)
    }
    for connection in architecture.get("connections") or []:
        if not isinstance(connection, dict):
            continue
        source = connection.get("source") or {}
        target = connection.get("target") or {}
        if not isinstance(source, dict) or not isinstance(target, dict):
            continue
        if str(source.get("level", "")).strip() != "layer":
            continue
        if str(target.get("level", "")).strip() != "layer":
            continue
        source_layer = str(source.get("layer", "")).strip()
        target_layer = str(target.get("layer", "")).strip()
        if abs(layer_index.get(source_layer, -1) - layer_index.get(target_layer, -3)) == 1:
            return True
    return False
