"""连接路径规划器：按 4 类生成 edge 路径（锚点 + waypoints）。

Phase 2：adjacent（相邻层）直线/折线。
Phase 3：same_layer（同层）直连 / 跨 section 折线。
Phase 5：cross_layer（跨层）外侧绕行 + lane 分配。
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Protocol

logger = logging.getLogger(__name__)


class CellLike(Protocol):
    cell_id: str
    x: float
    y: float
    width: float
    height: float


@dataclass(frozen=True)
class RoutedEdge:
    """渲染好的一条 edge：锚点 + waypoints。"""
    source_cell_id: str
    target_cell_id: str
    exit_x: str
    exit_y: str
    entry_x: str
    entry_y: str
    waypoints: list[tuple[float, float]] = field(default_factory=list)


SIDE_ANCHORS = {
    "left": ("0", "0.5"),
    "right": ("1", "0.5"),
    "top": ("0.5", "0"),
    "bottom": ("0.5", "1"),
}


def route_adaptive_blank(
    source: CellLike,
    target: CellLike,
    obstacles: list[CellLike],
    layout: dict | None = None,
    preferred_routes: list[RoutedEdge] | None = None,
    obstacle_padding: float = 4.0,
) -> RoutedEdge:
    """四边笛卡尔积试探路由，按空白优先、路径短次之选择路径。

    评分优先级：
    1. 穿过 item/header 等内容区域的长度，惩罚最大；
    2. 贴近内容区域的长度，惩罚次之；
    3. Manhattan 路径长度和折点数。
    """
    layout_box = _layout_box_from_cells([source, target, *obstacles], layout)
    candidates: list[RoutedEdge] = []
    candidates.extend(preferred_routes or [])
    x_lanes = _candidate_x_lanes(source, target, obstacles, layout_box, obstacle_padding)
    y_lanes = _candidate_y_lanes(source, target, obstacles, layout_box, obstacle_padding)
    for source_side, source_anchor in SIDE_ANCHORS.items():
        for target_side, target_anchor in SIDE_ANCHORS.items():
            start = _anchor_point(source, source_anchor)
            end = _anchor_point(target, target_anchor)
            for points in _candidate_point_lists(start, end, source_side, target_side, x_lanes, y_lanes):
                waypoints = _clean_waypoints([start, *points, end])
                candidates.append(RoutedEdge(
                    source_cell_id=source.cell_id,
                    target_cell_id=target.cell_id,
                    exit_x=source_anchor[0],
                    exit_y=source_anchor[1],
                    entry_x=target_anchor[0],
                    entry_y=target_anchor[1],
                    waypoints=waypoints,
                ))
    if not candidates:
        return route_adjacent(source, target)
    best = min(
        candidates,
        key=lambda edge: _route_score(source, target, edge, obstacles, obstacle_padding),
    )
    if preferred_routes:
        preferred = min(
            preferred_routes,
            key=lambda edge: _route_score(source, target, edge, obstacles, obstacle_padding),
        )
        best_score = _route_score(source, target, best, obstacles, obstacle_padding)
        preferred_score = _route_score(source, target, preferred, obstacles, obstacle_padding)
        if best_score[0] >= preferred_score[0] - 0.1:
            return preferred
    return best


def _layout_box_from_cells(cells: list[CellLike], layout: dict | None) -> dict[str, float]:
    min_left = min(cell.x for cell in cells)
    max_right = max(cell.x + cell.width for cell in cells)
    min_top = min(cell.y for cell in cells)
    max_bottom = max(cell.y + cell.height for cell in cells)
    if layout:
        min_left = min(min_left, float(layout.get("min_left_edge", min_left)))
        max_right = max(max_right, float(layout.get("max_right_edge", max_right)))
        min_top = min(min_top, float(layout.get("min_top_edge", min_top)))
        max_bottom = max(max_bottom, float(layout.get("max_bottom_edge", max_bottom)))
    return {
        "min_left_edge": min_left,
        "max_right_edge": max_right,
        "min_top_edge": min_top,
        "max_bottom_edge": max_bottom,
    }


def _candidate_x_lanes(
    source: CellLike,
    target: CellLike,
    obstacles: list[CellLike],
    layout: dict[str, float],
    padding: float,
) -> list[float]:
    values = {
        source.x + source.width / 2,
        target.x + target.width / 2,
        (source.x + source.width / 2 + target.x + target.width / 2) / 2,
        layout["min_left_edge"] - 32.0,
        layout["max_right_edge"] + 32.0,
    }
    for cell in obstacles:
        values.add(cell.x - padding)
        values.add(cell.x + cell.width + padding)
        values.add(cell.x + cell.width / 2)
    return sorted(values)


def _candidate_y_lanes(
    source: CellLike,
    target: CellLike,
    obstacles: list[CellLike],
    layout: dict[str, float],
    padding: float,
) -> list[float]:
    values = {
        source.y + source.height / 2,
        target.y + target.height / 2,
        (source.y + source.height / 2 + target.y + target.height / 2) / 2,
        layout["min_top_edge"] - 32.0,
        layout["max_bottom_edge"] + 32.0,
    }
    for cell in obstacles:
        values.add(cell.y - padding)
        values.add(cell.y + cell.height + padding)
        values.add(cell.y + cell.height / 2)
    return sorted(values)


def _anchor_point(cell: CellLike, anchor: tuple[str, str]) -> tuple[float, float]:
    return (
        cell.x + cell.width * float(anchor[0]),
        cell.y + cell.height * float(anchor[1]),
    )


def _candidate_point_lists(
    start: tuple[float, float],
    end: tuple[float, float],
    source_side: str,
    target_side: str,
    x_lanes: list[float],
    y_lanes: list[float],
) -> list[list[tuple[float, float]]]:
    out: list[list[tuple[float, float]]] = []
    if abs(start[0] - end[0]) <= 1.0 or abs(start[1] - end[1]) <= 1.0:
        out.append([])
    out.append([(start[0], end[1])])
    out.append([(end[0], start[1])])
    for lane_x in x_lanes:
        out.append([(lane_x, start[1]), (lane_x, end[1])])
    for lane_y in y_lanes:
        out.append([(start[0], lane_y), (end[0], lane_y)])
    return [
        points for points in out
        if _respects_side(start, end, points, source_side, target_side)
    ]


def _respects_side(
    start: tuple[float, float],
    end: tuple[float, float],
    points: list[tuple[float, float]],
    source_side: str,
    target_side: str,
) -> bool:
    first = points[0] if points else end
    last = points[-1] if points else start
    tolerance = 1.0
    if source_side == "left" and first[0] > start[0] + tolerance:
        return False
    if source_side == "right" and first[0] < start[0] - tolerance:
        return False
    if source_side == "top" and first[1] > start[1] + tolerance:
        return False
    if source_side == "bottom" and first[1] < start[1] - tolerance:
        return False
    if target_side == "left" and last[0] > end[0] + tolerance:
        return False
    if target_side == "right" and last[0] < end[0] - tolerance:
        return False
    if target_side == "top" and last[1] > end[1] + tolerance:
        return False
    if target_side == "bottom" and last[1] < end[1] - tolerance:
        return False
    return True


def _clean_waypoints(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    cleaned: list[tuple[float, float]] = []
    for point in points:
        if cleaned and _same_point(cleaned[-1], point):
            continue
        cleaned.append(point)
    i = 1
    while i < len(cleaned) - 1:
        previous = cleaned[i - 1]
        current = cleaned[i]
        following = cleaned[i + 1]
        same_x = abs(previous[0] - current[0]) <= 1.0 and abs(current[0] - following[0]) <= 1.0
        same_y = abs(previous[1] - current[1]) <= 1.0 and abs(current[1] - following[1]) <= 1.0
        if same_x or same_y:
            cleaned.pop(i)
        else:
            i += 1
    return cleaned[1:-1]


def _same_point(left: tuple[float, float], right: tuple[float, float]) -> bool:
    return abs(left[0] - right[0]) <= 1.0 and abs(left[1] - right[1]) <= 1.0


def _route_score(
    source: CellLike,
    target: CellLike,
    edge: RoutedEdge,
    obstacles: list[CellLike],
    padding: float,
) -> tuple[float, float, float, int]:
    start = _anchor_point(source, (edge.exit_x, edge.exit_y))
    end = _anchor_point(target, (edge.entry_x, edge.entry_y))
    points = [start, *edge.waypoints, end]
    crossing = 0.0
    near = 0.0
    length = 0.0
    for p1, p2 in zip(points, points[1:]):
        segment_length = abs(p2[0] - p1[0]) + abs(p2[1] - p1[1])
        length += segment_length
        for obstacle in obstacles:
            crossing += _segment_rect_cross_length(p1, p2, obstacle, 0.0)
            near += _segment_rect_cross_length(p1, p2, obstacle, padding) * 0.25
    return (crossing, near, length, len(edge.waypoints) * 16.0, len(edge.waypoints))


def _segment_rect_cross_length(
    p1: tuple[float, float],
    p2: tuple[float, float],
    rect: CellLike,
    padding: float,
) -> float:
    left = rect.x - padding
    right = rect.x + rect.width + padding
    top = rect.y - padding
    bottom = rect.y + rect.height + padding
    if abs(p1[1] - p2[1]) <= 1.0:
        y = p1[1]
        if not top < y < bottom:
            return 0.0
        x1, x2 = sorted([p1[0], p2[0]])
        return max(0.0, min(x2, right) - max(x1, left))
    if abs(p1[0] - p2[0]) <= 1.0:
        x = p1[0]
        if not left < x < right:
            return 0.0
        y1, y2 = sorted([p1[1], p2[1]])
        return max(0.0, min(y2, bottom) - max(y1, top))
    # 当前候选均为正交线。保留兜底，避免后续引入非正交点时零成本穿越。
    return math.hypot(p2[0] - p1[0], p2[1] - p1[1])


def route_adjacent(
    source: CellLike,
    target: CellLike,
    tolerance: float = 4.0,
) -> RoutedEdge:
    """相邻层连接：X 中心对齐则直线，否则 1 段折线（中点）。"""
    src_x_center = source.x + source.width / 2
    dst_x_center = target.x + target.width / 2
    source_above_target = source.y <= target.y
    src_anchor_y = source.y + source.height if source_above_target else source.y
    dst_anchor_y = target.y if source_above_target else target.y + target.height
    waypoints: list[tuple[float, float]] = []
    if abs(src_x_center - dst_x_center) > tolerance:
        mid_x = (src_x_center + dst_x_center) / 2
        mid_y = (src_anchor_y + dst_anchor_y) / 2
        waypoints.append((mid_x, mid_y))
    return RoutedEdge(
        source_cell_id=source.cell_id,
        target_cell_id=target.cell_id,
        exit_x="0.5", exit_y="1",
        entry_x="0.5", entry_y="0",
        waypoints=waypoints,
    ) if source_above_target else RoutedEdge(
        source_cell_id=source.cell_id,
        target_cell_id=target.cell_id,
        exit_x="0.5", exit_y="0",
        entry_x="0.5", entry_y="1",
        waypoints=waypoints,
    )


def route_adjacent_section_gap(
    source: CellLike,
    target: CellLike,
) -> RoutedEdge:
    """相邻层内侧 section 连接：从上/下边出入，水平段落在两 section 间空白带。"""
    src_x_center = source.x + source.width / 2
    dst_x_center = target.x + target.width / 2
    source_above_target = source.y <= target.y
    if source_above_target:
        src_anchor_y = source.y + source.height
        dst_anchor_y = target.y
        exit_y = "1"
        entry_y = "0"
    else:
        src_anchor_y = source.y
        dst_anchor_y = target.y + target.height
        exit_y = "0"
        entry_y = "1"
    lane_y = (src_anchor_y + dst_anchor_y) / 2
    return RoutedEdge(
        source_cell_id=source.cell_id,
        target_cell_id=target.cell_id,
        exit_x="0.5", exit_y=exit_y,
        entry_x="0.5", entry_y=entry_y,
        waypoints=[(src_x_center, lane_y), (dst_x_center, lane_y)],
    )


def route_adjacent_vertical_stem(
    source: CellLike,
    target: CellLike,
    stem: float = 8.0,
) -> RoutedEdge:
    """相邻层上到下连接：上下边出入，两端留短延伸，中间用竖向主段承载 label。"""
    src_x_center = source.x + source.width / 2
    dst_x_center = target.x + target.width / 2
    lane_x = (src_x_center + dst_x_center) / 2
    source_above_target = source.y <= target.y
    if source_above_target:
        src_anchor_y = source.y + source.height
        dst_anchor_y = target.y
        effective_stem = min(stem, max(1.0, (dst_anchor_y - src_anchor_y) / 2 - 1.0))
        return RoutedEdge(
            source_cell_id=source.cell_id,
            target_cell_id=target.cell_id,
            exit_x="0.5", exit_y="1",
            entry_x="0.5", entry_y="0",
            waypoints=[
                (src_x_center, src_anchor_y + effective_stem),
                (lane_x, src_anchor_y + effective_stem),
                (lane_x, dst_anchor_y - effective_stem),
                (dst_x_center, dst_anchor_y - effective_stem),
            ],
        )
    src_anchor_y = source.y
    dst_anchor_y = target.y + target.height
    effective_stem = min(stem, max(1.0, (src_anchor_y - dst_anchor_y) / 2 - 1.0))
    return RoutedEdge(
        source_cell_id=source.cell_id,
        target_cell_id=target.cell_id,
        exit_x="0.5", exit_y="0",
        entry_x="0.5", entry_y="1",
        waypoints=[
            (src_x_center, src_anchor_y - effective_stem),
            (lane_x, src_anchor_y - effective_stem),
            (lane_x, dst_anchor_y + effective_stem),
            (dst_x_center, dst_anchor_y + effective_stem),
        ],
    )


def route_cross_layer(
    source: CellLike,
    target: CellLike,
    layout: dict,
    side: str,
    lane_index: int,
    lane_gap: float = 24.0,
    margin: float = 20.0,
) -> RoutedEdge:
    """跨层绕行：从源 layer 左/右边出，沿外侧 lane 到目标 layer 左/右边入（spec §4.4）。

    side="right"：source.layer_idx < target.layer_idx（向下连），lane_x = max_right_edge + margin + lane_index * lane_gap
    side="left"：source.layer_idx > target.layer_idx（向上连），lane_x = min_left_edge - margin - lane_index * lane_gap
    """
    src_y_center = source.y + source.height / 2
    dst_y_center = target.y + target.height / 2
    if side == "right":
        lane_x = layout["max_right_edge"] + margin + lane_index * lane_gap
        exit_x = entry_x = "1"
    else:
        lane_x = layout["min_left_edge"] - margin - lane_index * lane_gap
        exit_x = entry_x = "0"
    return RoutedEdge(
        source_cell_id=source.cell_id,
        target_cell_id=target.cell_id,
        exit_x=exit_x, exit_y="0.5",
        entry_x=entry_x, entry_y="0.5",
        waypoints=[(lane_x, src_y_center), (lane_x, dst_y_center)],
    )


def assign_cross_layer_lanes(connections: list[dict]) -> list[dict]:
    """给跨层连接分配 side + lane_index（spec §4.4，Codex review IMPORTANT 3 二元 key）。

    src_idx < dst_idx → right；src_idx > dst_idx → left。
    同侧按 (_src_idx, _dst_idx) 升序分配 lane=0,1,2... 避免 Z 字形交叉。
    """
    right = sorted(
        [c for c in connections if c.get("_src_idx", -1) < c.get("_dst_idx", -2)],
        key=lambda c: (c.get("_src_idx", 0), c.get("_dst_idx", 0)),
    )
    left = sorted(
        [c for c in connections if c.get("_src_idx", -1) > c.get("_dst_idx", -2)],
        key=lambda c: (c.get("_src_idx", 0), c.get("_dst_idx", 0)),
    )
    out: list[dict] = []
    for idx, c in enumerate(right):
        decorated = dict(c)
        decorated["side"] = "right"
        decorated["lane_index"] = idx
        out.append(decorated)
    for idx, c in enumerate(left):
        decorated = dict(c)
        decorated["side"] = "left"
        decorated["lane_index"] = idx
        out.append(decorated)
    return out


def route_same_layer(
    source: CellLike,
    target: CellLike,
    between_sections: list[CellLike] | None = None,
    bottom_margin: float = 8.0,
) -> RoutedEdge:
    """同层连接：相邻 section 水平直连，跨 section 走下方折线（避开 section header）。

    spec §4.3：
    - 相邻直连：锚点 right_center → left_center（或反向）
    - 跨 section：waypoints 走 src/dst 底部下方 bottom_margin，避免穿过 section header banner
    """
    between_sections = between_sections or []
    if not between_sections:
        # 相邻直连
        if source.x < target.x:
            return RoutedEdge(
                source_cell_id=source.cell_id,
                target_cell_id=target.cell_id,
                exit_x="0.985", exit_y="0.5",
                entry_x="0.015", entry_y="0.5",
            )
        return RoutedEdge(
            source_cell_id=source.cell_id,
            target_cell_id=target.cell_id,
            exit_x="0.015", exit_y="0.5",
            entry_x="0.985", entry_y="0.5",
        )
    # 跨 section：走下方折线
    bottom_y = max(s.y + s.height for s in [source, target, *between_sections]) + bottom_margin
    src_x = source.x + source.width / 2
    dst_x = target.x + target.width / 2
    return RoutedEdge(
        source_cell_id=source.cell_id,
        target_cell_id=target.cell_id,
        exit_x="0.5", exit_y="1",
        entry_x="0.5", entry_y="1",
        waypoints=[(src_x, bottom_y), (dst_x, bottom_y)],
    )


def route_same_layer_top(
    source: CellLike,
    target: CellLike,
    top_margin: float = 8.0,
) -> RoutedEdge:
    """同层跨 section 的上方空白走廊：从 item/section 上边出入，避免压住下方 item 字体。"""
    top_y = min(source.y, target.y) - top_margin
    src_x = source.x + source.width / 2
    dst_x = target.x + target.width / 2
    return RoutedEdge(
        source_cell_id=source.cell_id,
        target_cell_id=target.cell_id,
        exit_x="0.5", exit_y="0",
        entry_x="0.5", entry_y="0",
        waypoints=[(src_x, top_y), (dst_x, top_y)],
    )


def route_same_layer_item_bottom_gap(
    source: CellLike,
    target: CellLike,
    bottom_gap: float = 11.0,
) -> RoutedEdge:
    """同层 item 跨 section 的下方空白走廊：只参考 item 底边，避免落到下一行 item 内。"""
    bottom_y = max(source.y + source.height, target.y + target.height) + bottom_gap
    src_x = source.x + source.width / 2
    dst_x = target.x + target.width / 2
    return RoutedEdge(
        source_cell_id=source.cell_id,
        target_cell_id=target.cell_id,
        exit_x="0.5", exit_y="1",
        entry_x="0.5", entry_y="1",
        waypoints=[(src_x, bottom_y), (dst_x, bottom_y)],
    )


def route_same_layer_item_outer_blank(
    source: CellLike,
    target: CellLike,
    layout_right: float,
    lane_index: int,
    top_margin: float = 8.0,
    bottom_gap: float = 11.0,
    outer_margin: float = 112.0,
    lane_gap: float = 32.0,
) -> RoutedEdge:
    """同层 item 跨 section 外侧空白绕行。

    内部只占用 item 上/下方的窄空档，文字可放到右侧外部 gutter，避免压 item 和 section 标题。
    """
    src_x = source.x + source.width / 2
    dst_x = target.x + target.width / 2
    top_y = min(source.y, target.y) - top_margin
    bottom_y = max(source.y + source.height, target.y + target.height) + bottom_gap
    label_start_x = layout_right + 12.0
    outer_x = layout_right + outer_margin + lane_index * lane_gap
    if lane_index % 2 == 0:
        first_y = bottom_y
        second_y = top_y
        exit_y = "1"
        entry_y = "0"
    else:
        first_y = top_y
        second_y = bottom_y
        exit_y = "0"
        entry_y = "1"
    return RoutedEdge(
        source_cell_id=source.cell_id,
        target_cell_id=target.cell_id,
        exit_x="0.5", exit_y=exit_y,
        entry_x="0.5", entry_y=entry_y,
        waypoints=[
            (src_x, first_y),
            (label_start_x, first_y),
            (outer_x, first_y),
            (outer_x, second_y),
            (label_start_x, second_y),
            (dst_x, second_y),
        ],
    )
