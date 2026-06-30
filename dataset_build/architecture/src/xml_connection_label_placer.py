"""连线 label 独立 mxCell 节点生成 + 最长段定位（spec §5）。

Phase 2：水平段定位（横向文本）。
Phase 5：竖向段定位（单字竖排）。
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)

MIN_HORIZONTAL_SEGMENT_LENGTH = 8.0  # 水平段相邻 section 间距常 8-10px，允许短段标签
MIN_VERTICAL_SEGMENT_LENGTH = 24.0  # 竖向段太短易压线，竖排不再适用
MIN_SHORT_SEGMENT_FALLBACK = 4.0  # vertical 短段 fallback 到横排的最低段长（避免段长 0 时也强加 label）
HORIZONTAL_OFFSET = 6.0
VERTICAL_OFFSET = 8.0
LABEL_FONT_SIZE = 12  # 与 SVG render_text_box 单行容纳的字号一致（Issue 2 修复后）
CHAR_HEIGHT = 14
VERTICAL_LABEL_WIDTH = 22
# 横向 label width 公式：中文字号 ≈ 字宽，再加 padding 让 SVG converter
# (render_text_box max_chars = (width-12)/(font_size*0.9)) 单行装下不 wrap。
HORIZONTAL_LABEL_CHAR_WIDTH = LABEL_FONT_SIZE + 3
HORIZONTAL_LABEL_PADDING = 8
HORIZONTAL_LABEL_HEIGHT = CHAR_HEIGHT + 8


@dataclass(frozen=True)
class LabelCell:
    cell_id: str
    value: str
    x_center: float
    y_center: float
    width: float
    height: float
    orientation: str  # "horizontal" / "vertical"
    font_size: int | None = None


def place_label(
    text: str,
    polyline: list[tuple[float, float]],
    edge_id: str,
    side: str = "auto",
) -> Optional[LabelCell]:
    """找最长段 → 放 label cell。

    text 为空 / 最长段 < MIN_SEGMENT_LENGTH 时返回 None。
    """
    if not text:
        return None
    longest = _find_longest_segment(polyline)
    if longest is None:
        return None
    p1, p2, length = longest
    mid_x = (p1[0] + p2[0]) / 2
    mid_y = (p1[1] + p2[1]) / 2
    orientation = _segment_orientation(p1, p2)
    min_length = MIN_HORIZONTAL_SEGMENT_LENGTH if orientation == "horizontal" else MIN_VERTICAL_SEGMENT_LENGTH
    if length < min_length:
        # vertical 短段 fallback：转横排放线右侧（Issue 3 layer-wide swap 后短直线场景）。
        # horizontal 短段保持 skip 原义（< 8px 实际就是相邻 section 间隙，没空间显示）。
        if orientation == "vertical" and length >= MIN_SHORT_SEGMENT_FALLBACK:
            return _build_horizontal_label(
                text, edge_id,
                x_center=mid_x + VERTICAL_OFFSET + _horizontal_label_width(text) / 2,
                y_center=mid_y,
            )
        return None
    if orientation == "horizontal":
        if side in {"compact", "compact_below"}:
            width = _compact_horizontal_label_width(text)
            height = 8.0
            y_center = mid_y + 5.0 if side == "compact_below" else mid_y - 5.0
            font_size = 7
        else:
            width = _horizontal_label_width(text)
            height = HORIZONTAL_LABEL_HEIGHT
            y_center = mid_y - HORIZONTAL_OFFSET - height / 2
            font_size = None
        if side == "below":
            y_center = mid_y + HORIZONTAL_OFFSET + height / 2
        return LabelCell(
            cell_id=f"label_{edge_id}",
            value=text,
            x_center=mid_x,
            y_center=y_center,
            width=width,
            height=height,
            orientation="horizontal",
            font_size=font_size,
        )
    # vertical 段：一律按"单字拆行竖排"排版（用户原话「文字竖向排列，每个字都换行」）。
    # side 语义改为 "lane 绕行方向"：
    # - side="left"（lane 在画布左侧）→ label 放线 **右侧**（lane 与 layer 之间，贴 layer）
    # - side="right"（lane 在画布右侧）→ label 放线 **左侧**（lane 与 layer 之间，贴 layer）
    # - side="auto"（adjacent / same_layer 默认）→ 默认放线右侧（与下层 cell 内部留白一致）
    chars = list(text)
    char_height = 10 if side == "tight_vertical" else CHAR_HEIGHT
    height = len(chars) * char_height + 4
    width = 20 if side == "tight_vertical" else VERTICAL_LABEL_WIDTH
    font_size = 10 if side == "tight_vertical" else None
    if side == "left":
        # lane 在画布左侧绕行 → label 放线右侧贴 layer
        x_center = mid_x + VERTICAL_OFFSET + width / 2
    elif side == "right":
        # lane 在画布右侧绕行 → label 放线左侧贴 layer
        x_center = mid_x - VERTICAL_OFFSET - width / 2
    else:
        x_center = mid_x + VERTICAL_OFFSET + width / 2
    return LabelCell(
        cell_id=f"label_{edge_id}",
        value="\n".join(chars),
        x_center=x_center,
        y_center=mid_y,
        width=width,
        height=height,
        orientation="vertical",
        font_size=font_size,
    )


def _horizontal_label_width(text: str) -> float:
    return max(len(text) * HORIZONTAL_LABEL_CHAR_WIDTH + HORIZONTAL_LABEL_PADDING, 32.0)


def _compact_horizontal_label_width(text: str) -> float:
    return max(len(text) * 10 + 8, 32.0)


def _build_horizontal_label(text: str, edge_id: str, x_center: float, y_center: float) -> "LabelCell":
    return LabelCell(
        cell_id=f"label_{edge_id}",
        value=text,
        x_center=x_center,
        y_center=y_center,
        width=_horizontal_label_width(text),
        height=HORIZONTAL_LABEL_HEIGHT,
        orientation="horizontal",
    )


def _find_longest_segment(
    polyline: list[tuple[float, float]],
) -> Optional[tuple[tuple[float, float], tuple[float, float], float]]:
    if len(polyline) < 2:
        return None
    longest: Optional[tuple[tuple[float, float], tuple[float, float], float]] = None
    for i in range(len(polyline) - 1):
        p1, p2 = polyline[i], polyline[i + 1]
        length = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        if longest is None or length > longest[2]:
            longest = (p1, p2, length)
    return longest


def _segment_orientation(p1: tuple[float, float], p2: tuple[float, float]) -> str:
    """按 spec §五-5 容差规则：dy <= 1 → horizontal；dx <= 1 → vertical；对角段按 dx vs dy 兜底。"""
    dx = abs(p2[0] - p1[0])
    dy = abs(p2[1] - p1[1])
    if dy <= 1.0:
        return "horizontal"
    if dx <= 1.0:
        return "vertical"
    return "horizontal" if dx >= dy else "vertical"
