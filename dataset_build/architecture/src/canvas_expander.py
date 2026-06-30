"""跨层 lane gutter 扩张器：在注入连线前调整 canvas 大小 + 左移 cell。

xml_connection_router.route_cross_layer 把 lane 放在 `min_left_edge - margin - lane * gap`
（左侧绕行）或 `max_right_edge + margin + lane * gap`（右侧绕行）。当 layer cell
紧贴 canvas 左/右边时，左侧 lane 会落到负坐标，被 drawio CLI 的 SVG 导出按
pageWidth 裁掉，于是用户看到「线和画布边重合」。

本模块在 inject_connections_into_drawio_xml 解析 XML 后、读取 cell 之前调用：
按所需 lane 数计算左右 gutter，把所有 vertex cell 整体右移让出左 gutter，并把
mxGraphModel.pageWidth 同步加大，给 lane 留出 viewBox 内的空间。

注入仅修改 vertex cell 的 mxGeometry.x 与 mxGraphModel.pageWidth；edge waypoint
不在此处理（注入连线时基于已 shift 的 cell 坐标重新计算 lane 位置即可）。
"""
from __future__ import annotations

import logging
import xml.etree.ElementTree as ET

logger = logging.getLogger(__name__)

DEFAULT_LANE_GAP = 24.0
DEFAULT_OUTER_MARGIN = 20.0


def expand_canvas_for_cross_layer(
    root: ET.Element,
    num_left_lanes: int,
    num_right_lanes: int,
    lane_gap: float = DEFAULT_LANE_GAP,
    outer_margin: float = DEFAULT_OUTER_MARGIN,
) -> tuple[float, float]:
    """根据跨层 lane 数量扩张 canvas，必要时把所有 vertex cell 右移。

    返回 (extra_left, extra_right)：左/右各加多少像素。
    - extra_left = num_left_lanes * lane_gap + outer_margin（如果 num_left_lanes > 0）
    - extra_right = num_right_lanes * lane_gap + outer_margin（如果 num_right_lanes > 0）
    若两边 lane 数都为 0，函数为 no-op。
    """
    extra_left = (num_left_lanes * lane_gap + outer_margin) if num_left_lanes > 0 else 0.0
    extra_right = (num_right_lanes * lane_gap + outer_margin) if num_right_lanes > 0 else 0.0
    if extra_left == 0.0 and extra_right == 0.0:
        return 0.0, 0.0

    model = root.find(".//mxGraphModel")
    if model is None:
        logger.warning("canvas_expander_skipped reason=mxGraphModel_not_found")
        return 0.0, 0.0

    if extra_left > 0:
        _shift_all_vertex_cells(model, extra_left)
    _expand_page_width(model, extra_left + extra_right)
    logger.info(
        "canvas_expanded extra_left=%.1f extra_right=%.1f num_left_lanes=%d num_right_lanes=%d",
        extra_left, extra_right, num_left_lanes, num_right_lanes,
    )
    return extra_left, extra_right


def _shift_all_vertex_cells(model: ET.Element, dx: float) -> None:
    """把所有 vertex=1 cell 的 mxGeometry.x 增加 dx。"""
    for cell in model.findall(".//mxCell"):
        if cell.get("vertex") != "1":
            continue
        geom = cell.find("mxGeometry")
        if geom is None:
            continue
        try:
            current_x = float(geom.get("x", "0"))
        except (TypeError, ValueError):
            continue
        geom.set("x", str(current_x + dx))


def _expand_page_width(model: ET.Element, dx: float) -> None:
    try:
        current = float(model.get("pageWidth", "0"))
    except (TypeError, ValueError):
        return
    model.set("pageWidth", str(current + dx))
