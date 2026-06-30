"""SVG 直渲器（v2.7 spec §6.3 + 红线 4），学习 XML preview 视觉范式。

布局策略（仿 drawio preview）：
- layer 垂直堆叠，宽度 = PAGE_WIDTH - 2*MARGIN
- 每个 layer 左侧 LABEL_WIDTH 窄条 + 汉字竖排单字
- layer 右侧按 section 等分宽度
- 每个 section = 顶部 banner（同色淡填充 + 标题）+ 下方 item 网格
- item 自动按数量分列（≤2 单列；≤6 两列；>6 三列）
- item 用圆角矩形卡片（rx=10），同色淡填充 + 同色边
- 三档配色：layer/section banner（饱和）→ item 卡片（淡）

防数据泄漏：不读 domain_template / ground_truth；只用 architecture.json + 内置 palette。
"""
from __future__ import annotations

import logging
from math import ceil
from typing import Any
from xml.sax.saxutils import escape

logger = logging.getLogger(__name__)

PAGE_WIDTH = 1600
MARGIN = 24
LAYER_HEIGHT = 180
LAYER_GAP = 16
LABEL_WIDTH = 44
LABEL_INNER_PADDING = 6
SECTION_GAP = 10
SECTION_OUTER_PADDING = 10
SECTION_BANNER_HEIGHT = 30
SECTION_INNER_PADDING_X = 10
SECTION_INNER_PADDING_Y = 10
ITEM_HEIGHT = 38
ITEM_GAP_X = 10
ITEM_GAP_Y = 8
ITEM_RADIUS = 10

LAYER_LABEL_FONT = 14
LAYER_LABEL_LINE_HEIGHT = 18
SECTION_FONT = 13
ITEM_FONT = 12
EMPTY_FONT = 12

# 三档配色（仿 drawio palette）
# - layer_fill：layer 外框淡填充 / 竖排 label 框背景
# - section_fill：section banner 背景
# - item_fill：item 卡片背景
# - stroke：layer / section 边框 + banner 文字底框
# - item_stroke：item 卡片边框
DEFAULT_PALETTE = [
    {"layer_fill": "#dae8fc", "section_fill": "#d9e8fb",
     "item_fill": "#edf5ff", "stroke": "#6c8ebf", "item_stroke": "#5b86b8"},
    {"layer_fill": "#d5e8d4", "section_fill": "#d5e8d4",
     "item_fill": "#eaf7e7", "stroke": "#82b366", "item_stroke": "#6aa84f"},
    {"layer_fill": "#fff2cc", "section_fill": "#ffd966",
     "item_fill": "#ffe599", "stroke": "#d6b656", "item_stroke": "#d6b656"},
    {"layer_fill": "#e1d5e7", "section_fill": "#e1d5e7",
     "item_fill": "#f2e9f7", "stroke": "#9673a6", "item_stroke": "#8e44ad"},
    {"layer_fill": "#d5f5ff", "section_fill": "#d5f5ff",
     "item_fill": "#e8fbff", "stroke": "#00acc1", "item_stroke": "#00acc1"},
    {"layer_fill": "#f8cecc", "section_fill": "#f8d7d3",
     "item_fill": "#ffeae7", "stroke": "#b85450", "item_stroke": "#b85450"},
    {"layer_fill": "#eeeeee", "section_fill": "#eeeeee",
     "item_fill": "#f7f7f7", "stroke": "#666666", "item_stroke": "#666666"},
]


def render_architecture_to_svg(architecture: dict[str, Any]) -> str:
    """architecture.json → SVG 字符串。空 layers 不崩，emit warning。"""
    layers = architecture.get("layers", []) or []
    if not layers:
        logger.warning(
            "direct_svg_renderer_empty_layers arch_title=%r 未抽取到 layer",
            architecture.get("title"),
        )
        placeholder_h = 240
        return _wrap_svg(
            [_text(PAGE_WIDTH // 2, placeholder_h // 2,
                   "（原文未抽取到 layer）", EMPTY_FONT, anchor="middle")],
            width=PAGE_WIDTH, height=placeholder_h,
        )

    body_parts: list[str] = []
    inner_width = PAGE_WIDTH - 2 * MARGIN
    y = MARGIN
    for idx, layer in enumerate(layers):
        palette = DEFAULT_PALETTE[idx % len(DEFAULT_PALETTE)]
        body_parts.append(
            _render_layer(layer, x=MARGIN, y=y, width=inner_width, palette=palette)
        )
        y += LAYER_HEIGHT + LAYER_GAP

    total_height = y - LAYER_GAP + MARGIN
    return _wrap_svg(body_parts, width=PAGE_WIDTH, height=total_height)


def _render_layer(layer: dict, *, x: int, y: int, width: int, palette: dict) -> str:
    name = str(layer.get("name", "(未命名 layer)"))
    sections = layer.get("sections", []) or []
    parts: list[str] = []

    # 1. layer 外框（淡填充）
    parts.append(_rect(
        x, y, width, LAYER_HEIGHT,
        fill=palette["layer_fill"], fill_opacity=0.25,
        stroke=palette["stroke"], stroke_width=2,
    ))

    # 2. 左侧 layer 标签：窄条（饱和底）+ 汉字竖排
    parts.append(_rect(
        x, y, LABEL_WIDTH, LAYER_HEIGHT,
        fill=palette["layer_fill"], stroke=palette["stroke"], stroke_width=1,
    ))
    parts.append(_render_vertical_label(
        name, cx=x + LABEL_WIDTH // 2,
        zone_top=y, zone_height=LAYER_HEIGHT,
        font_size=LAYER_LABEL_FONT,
        line_height=LAYER_LABEL_LINE_HEIGHT,
    ))

    # 3. section 区域
    section_area_x = x + LABEL_WIDTH + LABEL_INNER_PADDING
    section_area_width = width - LABEL_WIDTH - LABEL_INNER_PADDING - SECTION_OUTER_PADDING
    section_area_y = y + SECTION_OUTER_PADDING
    section_area_height = LAYER_HEIGHT - 2 * SECTION_OUTER_PADDING

    if not sections:
        return "".join(parts)

    n = len(sections)
    total_gap = SECTION_GAP * (n - 1)
    sec_w = (section_area_width - total_gap) // n
    for s_idx, section in enumerate(sections):
        sx = section_area_x + s_idx * (sec_w + SECTION_GAP)
        parts.append(_render_section(
            section,
            x=sx, y=section_area_y,
            width=sec_w, height=section_area_height,
            palette=palette,
        ))
    return "".join(parts)


def _render_section(section: dict, *, x: int, y: int, width: int,
                    height: int, palette: dict) -> str:
    title = str(section.get("title", ""))
    items = [str(it) for it in (section.get("items", []) or [])]
    parts: list[str] = []

    # 1. section 外框（白底 + 同色边）
    parts.append(_rect(
        x, y, width, height,
        fill="#ffffff", stroke=palette["stroke"], stroke_width=1,
    ))

    # 2. banner：顶部同色淡条 + 居中标题
    parts.append(_rect(
        x, y, width, SECTION_BANNER_HEIGHT,
        fill=palette["section_fill"], stroke=palette["stroke"], stroke_width=1,
    ))
    parts.append(_text(
        x + width // 2, y + SECTION_BANNER_HEIGHT // 2 + 1,
        escape(title), SECTION_FONT,
        anchor="middle", baseline="middle", bold=True,
    ))

    # 3. items 网格
    if not items:
        return "".join(parts)

    items_x = x + SECTION_INNER_PADDING_X
    items_y = y + SECTION_BANNER_HEIGHT + SECTION_INNER_PADDING_Y
    items_w = width - 2 * SECTION_INNER_PADDING_X
    items_h = height - SECTION_BANNER_HEIGHT - 2 * SECTION_INNER_PADDING_Y

    cols = _pick_column_count(len(items))
    rows = ceil(len(items) / cols)
    cell_w = (items_w - ITEM_GAP_X * (cols - 1)) // cols if cols > 0 else items_w
    # 行高优先用 ITEM_HEIGHT，若 items_h 容不下则等分
    needed_h = rows * ITEM_HEIGHT + (rows - 1) * ITEM_GAP_Y
    if needed_h > items_h and rows > 0:
        cell_h = (items_h - ITEM_GAP_Y * (rows - 1)) // rows
    else:
        cell_h = ITEM_HEIGHT

    for i, item_text in enumerate(items):
        col = i % cols
        row = i // cols
        ix = items_x + col * (cell_w + ITEM_GAP_X)
        iy = items_y + row * (cell_h + ITEM_GAP_Y)
        parts.append(_rect(
            ix, iy, cell_w, cell_h,
            fill=palette["item_fill"], stroke=palette["item_stroke"], stroke_width=1,
            rx=ITEM_RADIUS, ry=ITEM_RADIUS,
        ))
        parts.append(_text(
            ix + cell_w // 2, iy + cell_h // 2,
            escape(item_text), ITEM_FONT,
            anchor="middle", baseline="middle",
        ))
    return "".join(parts)


def _pick_column_count(item_count: int) -> int:
    """item 自适应分列。"""
    if item_count <= 2:
        return 1
    if item_count <= 6:
        return 2
    if item_count <= 12:
        return 3
    return 4


def _render_vertical_label(text: str, *, cx: int, zone_top: int,
                           zone_height: int, font_size: int,
                           line_height: int) -> str:
    """竖排单字 label。每个字符独立 <text>。"""
    chars = [c for c in text if c.strip()]
    if not chars:
        return ""
    total_h = len(chars) * line_height
    start_y = zone_top + (zone_height - total_h) // 2 + line_height // 2
    out: list[str] = []
    for i, ch in enumerate(chars):
        cy = start_y + i * line_height
        out.append(_text(cx, cy, escape(ch), font_size,
                         anchor="middle", baseline="middle"))
    return "".join(out)


def _rect(x: int, y: int, w: int, h: int, *,
          fill: str = "none", stroke: str = "#000000",
          stroke_width: float = 1, fill_opacity: float | None = None,
          rx: int = 0, ry: int = 0) -> str:
    attrs = [
        f'x="{x}"', f'y="{y}"', f'width="{w}"', f'height="{h}"',
        f'fill="{fill}"', f'stroke="{stroke}"', f'stroke-width="{stroke_width}"',
    ]
    if fill_opacity is not None:
        attrs.append(f'fill-opacity="{fill_opacity}"')
    if rx > 0:
        attrs.append(f'rx="{rx}"')
    if ry > 0:
        attrs.append(f'ry="{ry}"')
    return f'<rect {" ".join(attrs)}/>'


def _text(x: int, y: int, content: str, size: int, *,
          anchor: str = "start", baseline: str | None = None,
          bold: bool = False) -> str:
    attrs = [
        f'x="{x}"', f'y="{y}"',
        'font-family="sans-serif"',
        f'font-size="{size}"',
        f'text-anchor="{anchor}"',
        'fill="#222"',
    ]
    if baseline:
        attrs.append(f'dominant-baseline="{baseline}"')
    if bold:
        attrs.append('font-weight="bold"')
    return f'<text {" ".join(attrs)}>{content}</text>'


def _wrap_svg(parts: list[str], *, width: int, height: int) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" '
        f'preserveAspectRatio="xMidYMid meet">'
        f'<rect width="100%" height="100%" fill="white"/>'
        + "".join(parts) +
        "</svg>"
    )
