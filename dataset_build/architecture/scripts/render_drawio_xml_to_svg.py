#!/usr/bin/env python3
from __future__ import annotations

import argparse
import html
import xml.etree.ElementTree as ET
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Render a simple draw.io mxfile XML into SVG.")
    parser.add_argument("xml_path", type=Path)
    parser.add_argument("svg_path", type=Path)
    args = parser.parse_args()

    svg_text = render_drawio_xml_to_svg(args.xml_path.read_text(encoding="utf-8"))
    args.svg_path.write_text(svg_text, encoding="utf-8")


def render_drawio_xml_to_svg(xml_text: str) -> str:
    root = ET.fromstring(xml_text)
    graph_root = root.find("./diagram/mxGraphModel/root")
    if graph_root is None:
        raise ValueError("mxGraph root not found")

    shapes: list[dict[str, object]] = []
    edges: list[dict[str, object]] = []
    max_x = 0.0
    max_y = 0.0
    for cell in graph_root.findall("mxCell"):
        if cell.get("vertex") == "1":
            geometry = cell.find("mxGeometry")
            if geometry is None:
                continue
            x = float(geometry.get("x", "0"))
            y = float(geometry.get("y", "0"))
            width = float(geometry.get("width", "0"))
            height = float(geometry.get("height", "0"))
            style = cell.get("style", "")
            value = clean_drawio_value(cell.get("value", "") or "")
            shapes.append(
                {
                    "id": cell.get("id", ""),
                    "x": x,
                    "y": y,
                    "width": width,
                    "height": height,
                    "style": style,
                    "value": value,
                }
            )
            max_x = max(max_x, x + width)
            max_y = max(max_y, y + height)
            continue
        if cell.get("edge") == "1":
            geometry = cell.find("mxGeometry")
            if geometry is None:
                continue
            source = geometry.find("./mxPoint[@as='sourcePoint']")
            target = geometry.find("./mxPoint[@as='targetPoint']")
            source_side: str | None = None
            target_side: str | None = None
            if source is not None and target is not None:
                sx = float(source.get("x", "0"))
                sy = float(source.get("y", "0"))
                tx = float(target.get("x", "0"))
                ty = float(target.get("y", "0"))
            else:
                source_shape = _shape_by_id(shapes, cell.get("source", ""))
                target_shape = _shape_by_id(shapes, cell.get("target", ""))
                if source_shape is None or target_shape is None:
                    continue
                sx, sy, tx, ty, source_side, target_side = _nearest_side_points(
                    source_shape, target_shape, cell.get("style", "")
                )
            # 读取 Array as="points" 中间 waypoints（cross_layer lane 区分依赖此处）。
            # 当 edge 同 source/target 但走不同 lane 时，没有 waypoints SVG 会渲染重合。
            waypoints: list[tuple[float, float]] = []
            points_array = geometry.find("./Array[@as='points']")
            if points_array is not None:
                for wp in points_array.findall("mxPoint"):
                    try:
                        waypoints.append((float(wp.get("x", "0")), float(wp.get("y", "0"))))
                    except (TypeError, ValueError):
                        continue
            edges.append(
                {
                    "sx": sx,
                    "sy": sy,
                    "tx": tx,
                    "ty": ty,
                    "source_side": source_side,
                    "target_side": target_side,
                    "style": cell.get("style", ""),
                    "value": clean_drawio_value(cell.get("value", "") or ""),
                    "waypoints": waypoints,
                }
            )
            max_x = max(max_x, sx, tx, *(wp[0] for wp in waypoints))
            max_y = max(max_y, sy, ty, *(wp[1] for wp in waypoints))
            continue

    width = int(max_x + 40)
    height = int(max_y + 40)
    display_width = width
    display_height = height
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{display_width}" height="{display_height}" viewBox="0 0 {width} {height}" preserveAspectRatio="xMidYMid meet">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<defs>'
        '<marker id="arrow" markerWidth="10" markerHeight="8" refX="9" refY="4" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L10,4 L0,8 z" fill="#333"/></marker>'
        '<marker id="arrow-small" markerWidth="5" markerHeight="4" refX="4.5" refY="2" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L5,2 L0,4 z" fill="#333"/></marker>'
        '</defs>',
    ]

    background_shapes = [shape for shape in shapes if float(shape["width"]) * float(shape["height"]) >= 60000]
    foreground_shapes = [shape for shape in shapes if shape not in background_shapes]

    for shape in background_shapes:
        parts.extend(render_shape(shape))

    for shape in foreground_shapes:
        parts.extend(render_shape(shape))

    label_context = {
        "obstacles": _text_obstacle_rects(shapes),
        "layer_gaps": _layer_gaps(shapes),
        "occupied": [],
        "routed_segments": [],
    }
    edge_label_parts: list[str] = []
    for edge in edges:
        edge_path_parts, label_parts = render_edge(edge, label_context)
        parts.extend(edge_path_parts)
        edge_label_parts.extend(label_parts)
    parts.extend(edge_label_parts)

    parts.append("</svg>")
    return "".join(parts)


def render_edge(edge: dict[str, object], label_context: dict[str, object] | None = None) -> tuple[list[str], list[str]]:
    sx = float(edge["sx"])
    sy = float(edge["sy"])
    tx = float(edge["tx"])
    ty = float(edge["ty"])
    style = parse_style(str(edge["style"]))
    stroke = style.get("strokeColor", "#333333")
    dash = ' stroke-dasharray="6 5"' if style.get("dashed") == "1" else ""
    marker_id = "arrow-small" if _is_small_arrow(style) else "arrow"
    waypoints_raw = edge.get("waypoints")
    waypoints: list[tuple[float, float]] = (
        [(float(x), float(y)) for x, y in waypoints_raw]
        if isinstance(waypoints_raw, list) else []
    )
    if waypoints:
        # 走严格 waypoints 路径：source 锚点 → 中间 waypoints → target 锚点。
        # 跳过 _orthogonal_points 自动 routing 与 layer gap 重布线，
        # 否则 cross_layer lane 区分会被掩盖（同 source/target 算出同一条折线）。
        points = [(sx, sy), *waypoints, (tx, ty)]
    else:
        points = _orthogonal_points(
            sx,
            sy,
            tx,
            ty,
            source_side=edge.get("source_side") if isinstance(edge.get("source_side"), str) else None,
            target_side=edge.get("target_side") if isinstance(edge.get("target_side"), str) else None,
        )
        points = _route_middle_segment_through_layer_gap(points, label_context)
    path_d = "M" + " L".join(f"{x},{y}" for x, y in points)
    path_parts = [
        f'<path d="{path_d}" stroke="{stroke}" stroke-width="1.4"{dash} fill="none" marker-end="url(#{marker_id})"/>'
    ]
    label_parts: list[str] = []
    value = str(edge["value"]).strip()
    if value:
        label_x, label_y, label_rect = _choose_edge_label_position(points, value, label_context)
        if label_context is not None:
            occupied = label_context.get("occupied")
            if isinstance(occupied, list):
                occupied.append(label_rect)
        safe_value = html.escape(value)
        label_parts.append(
            f'<rect x="{label_rect[0]}" y="{label_rect[1]}" '
            f'width="{label_rect[2]}" height="{label_rect[3]}" rx="4" ry="4" '
            'fill="white" fill-opacity="1" stroke="none"/>'
        )
        label_parts.append(
            f'<text x="{label_x}" y="{label_y}" text-anchor="middle" font-size="11" fill="#222">{safe_value}</text>'
        )
    return path_parts, label_parts


def _is_small_arrow(style: dict[str, str]) -> bool:
    try:
        return float(style.get("endSize", "0")) <= 3.0 and "endSize" in style
    except ValueError:
        return False


def _orthogonal_points(
    sx: float,
    sy: float,
    tx: float,
    ty: float,
    source_side: str | None = None,
    target_side: str | None = None,
    stub: float = 20.0,
) -> list[tuple[float, float]]:
    """按锚点方位生成正交折线点，确保起、终段都垂直于所连接的边。

    - 双"上/下"边：垂直 Z 路由（起终段都竖直），同边时往离形状更远的方向加 stub。
    - 双"左/右"边：水平 Z 路由（起终段都横向），同边时加 stub。
    - 一侧上/下、一侧左/右：L 路由（起垂直、终水平，或反之）。
    - 锚点方位缺失：回退到旧的"水平→竖直→水平"Z 路由。
    """
    src_vert = source_side in {"top", "bottom"}
    src_horiz = source_side in {"left", "right"}
    tgt_vert = target_side in {"top", "bottom"}
    tgt_horiz = target_side in {"left", "right"}

    # 共线直连：仅当方位允许（双竖边 + sx 重合，或双横边 + sy 重合）才合并成两点。
    if abs(sx - tx) < 1 and src_vert and tgt_vert:
        return [(sx, sy), (tx, ty)]
    if abs(sy - ty) < 1 and src_horiz and tgt_horiz:
        return [(sx, sy), (tx, ty)]

    if src_vert and tgt_vert:
        if source_side == target_side:
            stub_y = (min(sy, ty) - stub) if source_side == "top" else (max(sy, ty) + stub)
            return [(sx, sy), (sx, stub_y), (tx, stub_y), (tx, ty)]
        mid_y = (sy + ty) / 2
        return [(sx, sy), (sx, mid_y), (tx, mid_y), (tx, ty)]

    if src_horiz and tgt_horiz:
        if source_side == target_side:
            stub_x = (min(sx, tx) - stub) if source_side == "left" else (max(sx, tx) + stub)
            return [(sx, sy), (stub_x, sy), (stub_x, ty), (tx, ty)]
        mid_x = (sx + tx) / 2
        return [(sx, sy), (mid_x, sy), (mid_x, ty), (tx, ty)]

    if src_vert and tgt_horiz:
        return [(sx, sy), (sx, ty), (tx, ty)]
    if src_horiz and tgt_vert:
        return [(sx, sy), (tx, sy), (tx, ty)]

    # 兼容路径：方位未知（如自由端点 sourcePoint/targetPoint），保留旧 Z 路由。
    if abs(sx - tx) < 1 or abs(sy - ty) < 1:
        return [(sx, sy), (tx, ty)]
    mid_x = (sx + tx) / 2
    return [(sx, sy), (mid_x, sy), (mid_x, ty), (tx, ty)]


def _route_middle_segment_through_layer_gap(
    points: list[tuple[float, float]],
    label_context: dict[str, object] | None,
) -> list[tuple[float, float]]:
    if len(points) != 4:
        return points
    (sx, sy), (x1, y1), (x2, y2), (tx, ty) = points
    if abs(y1 - y2) >= 1 or abs(sx - x1) >= 1 or abs(x2 - tx) >= 1:
        return points

    segment_left = min(x1, x2)
    segment_right = max(x1, x2)
    route_top = min(sy, ty, y1)
    route_bottom = max(sy, ty, y1)
    best_gap: tuple[float, float, float, float] | None = None
    best_overlap = 0.0
    for gap in _context_rects(label_context, "layer_gaps"):
        gap_x, gap_y, gap_width, gap_height = gap
        gap_center_y = gap_y + gap_height / 2
        if not route_top <= gap_center_y <= route_bottom:
            continue
        overlap = min(segment_right, gap_x + gap_width) - max(segment_left, gap_x)
        if overlap > best_overlap:
            best_overlap = overlap
            best_gap = gap
    if best_gap is None or best_overlap < 1:
        return points

    new_y = _assign_gap_lane_y(best_gap, segment_left, segment_right, label_context)
    return [(sx, sy), (x1, new_y), (x2, new_y), (tx, ty)]


def _assign_gap_lane_y(
    gap: tuple[float, float, float, float],
    segment_left: float,
    segment_right: float,
    label_context: dict[str, object] | None,
) -> float:
    _, gap_y, _, gap_height = gap
    center_y = gap_y + gap_height / 2
    candidates = _gap_lane_y_candidates(gap_y, gap_height)
    routed_segments = _context_routed_segments(label_context)
    best_y = candidates[0]
    best_score: float | None = None
    for candidate_y in candidates:
        score = abs(candidate_y - center_y)
        for routed_gap, routed_left, routed_right, routed_y in routed_segments:
            if not _same_rect(gap, routed_gap):
                continue
            if min(segment_right, routed_right) - max(segment_left, routed_left) <= 1:
                continue
            y_distance = abs(candidate_y - routed_y)
            if y_distance < 4.0:
                score += 1000.0 - y_distance * 10.0
        if best_score is None or score < best_score:
            best_score = score
            best_y = candidate_y
    if label_context is not None:
        routed = label_context.get("routed_segments")
        if isinstance(routed, list):
            routed.append((gap, segment_left, segment_right, best_y))
    return best_y


def _gap_lane_y_candidates(gap_y: float, gap_height: float) -> list[float]:
    center_y = gap_y + gap_height / 2
    candidates = [center_y]
    for offset in (4.0, 6.0, 8.0, 10.0, 12.0):
        upper = center_y - offset
        lower = center_y + offset
        if upper >= gap_y + 1:
            candidates.append(upper)
        if lower <= gap_y + gap_height - 1:
            candidates.append(lower)
    return candidates


def _context_routed_segments(
    label_context: dict[str, object] | None,
) -> list[tuple[tuple[float, float, float, float], float, float, float]]:
    if label_context is None:
        return []
    value = label_context.get("routed_segments")
    if not isinstance(value, list):
        return []
    segments: list[tuple[tuple[float, float, float, float], float, float, float]] = []
    for item in value:
        if not isinstance(item, tuple) or len(item) != 4:
            continue
        gap, left, right, y = item
        if not isinstance(gap, tuple) or len(gap) != 4:
            continue
        segments.append((
            (float(gap[0]), float(gap[1]), float(gap[2]), float(gap[3])),
            float(left),
            float(right),
            float(y),
        ))
    return segments


def _same_rect(
    first: tuple[float, float, float, float],
    second: tuple[float, float, float, float],
) -> bool:
    return all(abs(first[index] - second[index]) < 1 for index in range(4))


def _choose_edge_label_position(
    points: list[tuple[float, float]],
    value: str,
    label_context: dict[str, object] | None,
) -> tuple[float, float, tuple[float, float, float, float]]:
    default_x, default_y = _edge_line_label_position(points)
    candidates = [(default_x, default_y, 20.0)]
    label_width = max(48.0, len(value) * 12.0)
    label_height = 18.0
    for gap in _context_rects(label_context, "layer_gaps"):
        candidates.extend(_gap_label_candidates(points, gap, label_width, label_height))
    candidates.extend(_segment_label_candidates(points))

    obstacles = _context_rects(label_context, "obstacles")
    occupied = _context_rects(label_context, "occupied")
    best: tuple[float, float, tuple[float, float, float, float]] | None = None
    best_score: float | None = None
    for line_x, line_y, base_penalty in candidates:
        rect = _label_rect(line_x, line_y, label_width, label_height)
        score = base_penalty + abs(line_x - default_x) * 0.08 + abs(line_y - default_y) * 0.08
        if _rect_in_any(rect, _context_rects(label_context, "layer_gaps")):
            score -= 700.0
        for obstacle in obstacles:
            score += _rect_overlap_area(rect, obstacle) * 35.0
        for placed in occupied:
            score += _rect_overlap_area(rect, placed) * 80.0
        if best_score is None or score < best_score:
            best_score = score
            best = (line_x, line_y + 4.0, rect)
    if best is None:
        rect = _label_rect(default_x, default_y, label_width, label_height)
        return default_x, default_y + 4.0, rect
    return best


def _gap_label_candidates(
    points: list[tuple[float, float]],
    gap: tuple[float, float, float, float],
    label_width: float,
    label_height: float,
) -> list[tuple[float, float, float]]:
    gap_x, gap_y, gap_width, gap_height = gap
    if gap_width < label_width * 0.6 or gap_height < label_height * 0.6:
        return []
    gap_right = gap_x + gap_width
    gap_bottom = gap_y + gap_height
    candidates: list[tuple[float, float, float]] = []
    seen: set[tuple[float, float]] = set()

    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        if abs(y1 - y2) < 1:
            if not gap_y <= y1 <= gap_bottom:
                continue
            left = max(min(x1, x2), gap_x + label_width / 2)
            right = min(max(x1, x2), gap_right - label_width / 2)
            if left > right:
                continue
            x = (left + right) / 2
            y = y1
            available_length = right - left
        elif abs(x1 - x2) < 1:
            if not gap_x <= x1 <= gap_right:
                continue
            top = max(min(y1, y2), gap_y + label_height / 2)
            bottom = min(max(y1, y2), gap_bottom - label_height / 2)
            if top > bottom:
                continue
            x = x1
            y = (top + bottom) / 2
            available_length = bottom - top
        else:
            continue
        key = (round(x, 1), round(y, 1))
        if key in seen:
            continue
        seen.add(key)
        candidates.append((x, y, -available_length * 0.6))
    return candidates


def _segment_label_candidates(points: list[tuple[float, float]]) -> list[tuple[float, float, float]]:
    candidates: list[tuple[float, float, float]] = []
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        length = abs(x1 - x2) + abs(y1 - y2)
        if abs(x1 - x2) < 1:
            candidates.append((x1, (y1 + y2) / 2, 40.0 - length * 0.15))
            continue
        candidates.append(((x1 + x2) / 2, y1, 40.0 - length * 0.15))
    return candidates


def _text_obstacle_rects(shapes: list[dict[str, object]]) -> list[tuple[float, float, float, float]]:
    rects: list[tuple[float, float, float, float]] = []
    for shape in shapes:
        if not str(shape.get("value", "")).strip():
            continue
        rects.append(_shape_rect(shape))
    return rects


def _layer_gaps(shapes: list[dict[str, object]]) -> list[tuple[float, float, float, float]]:
    background_shapes = [shape for shape in shapes if _is_layer_background_shape(shape)]
    layer_shapes = sorted(
        [shape for shape in background_shapes if not _is_contained_by_larger_background(shape, background_shapes)],
        key=lambda shape: (float(shape["y"]), float(shape["x"])),
    )
    if len(layer_shapes) < 2:
        layer_shapes = sorted(background_shapes, key=lambda shape: (float(shape["y"]), float(shape["x"])))

    gaps: list[tuple[float, float, float, float]] = []
    for upper, lower in zip(layer_shapes, layer_shapes[1:]):
        upper_bottom = float(upper["y"]) + float(upper["height"])
        lower_top = float(lower["y"])
        gap_height = lower_top - upper_bottom
        if gap_height < 8:
            continue
        gap_x = max(float(upper["x"]), float(lower["x"]))
        gap_right = min(float(upper["x"]) + float(upper["width"]), float(lower["x"]) + float(lower["width"]))
        if gap_right - gap_x < 40:
            continue
        gaps.append((gap_x, upper_bottom, gap_right - gap_x, gap_height))
    return gaps


def _is_contained_by_larger_background(
    shape: dict[str, object],
    background_shapes: list[dict[str, object]],
) -> bool:
    sx, sy, sw, sh = _shape_rect(shape)
    shape_area = sw * sh
    for other in background_shapes:
        if other is shape:
            continue
        ox, oy, ow, oh = _shape_rect(other)
        if ow * oh <= shape_area:
            continue
        if sx >= ox - 1 and sy >= oy - 1 and sx + sw <= ox + ow + 1 and sy + sh <= oy + oh + 1:
            return True
    return False


def _is_layer_background_shape(shape: dict[str, object]) -> bool:
    if str(shape.get("value", "")).strip():
        return False
    width = float(shape["width"])
    height = float(shape["height"])
    return width >= 300 and height >= 60 and width * height >= 30000


def _shape_rect(shape: dict[str, object]) -> tuple[float, float, float, float]:
    return (float(shape["x"]), float(shape["y"]), float(shape["width"]), float(shape["height"]))


def _label_rect(label_x: float, line_y: float, width: float, height: float) -> tuple[float, float, float, float]:
    return (label_x - width / 2, line_y - height / 2, width, height)


def _context_rects(label_context: dict[str, object] | None, key: str) -> list[tuple[float, float, float, float]]:
    if label_context is None:
        return []
    value = label_context.get(key)
    if not isinstance(value, list):
        return []
    rects: list[tuple[float, float, float, float]] = []
    for item in value:
        if not isinstance(item, tuple) or len(item) != 4:
            continue
        rects.append((float(item[0]), float(item[1]), float(item[2]), float(item[3])))
    return rects


def _rect_in_any(rect: tuple[float, float, float, float], containers: list[tuple[float, float, float, float]]) -> bool:
    rx, ry, rw, rh = rect
    for cx, cy, cw, ch in containers:
        if rx >= cx - 1 and ry >= cy - 1 and rx + rw <= cx + cw + 1 and ry + rh <= cy + ch + 1:
            return True
    return False


def _rect_overlap_area(
    first: tuple[float, float, float, float],
    second: tuple[float, float, float, float],
) -> float:
    ax, ay, aw, ah = first
    bx, by, bw, bh = second
    overlap_w = min(ax + aw, bx + bw) - max(ax, bx)
    overlap_h = min(ay + ah, by + bh) - max(ay, by)
    if overlap_w <= 0 or overlap_h <= 0:
        return 0.0
    return overlap_w * overlap_h

def _edge_line_label_position(points: list[tuple[float, float]]) -> tuple[float, float]:
    best: tuple[float, float] | None = None
    best_length = -1.0
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        length = abs(x1 - x2) + abs(y1 - y2)
        if length > best_length:
            best_length = length
            best = ((x1 + x2) / 2, (y1 + y2) / 2)
    if best is not None:
        return best
    sx, sy = points[0]
    tx, ty = points[-1]
    return (sx + tx) / 2, (sy + ty) / 2


def _shape_by_id(shapes: list[dict[str, object]], shape_id: str) -> dict[str, object] | None:
    for shape in shapes:
        if shape.get("id") == shape_id:
            return shape
    return None


def _shape_center(shape: dict[str, object]) -> tuple[float, float]:
    return (
        float(shape["x"]) + float(shape["width"]) / 2,
        float(shape["y"]) + float(shape["height"]) / 2,
    )


def _nearest_side_points(
    source_shape: dict[str, object],
    target_shape: dict[str, object],
    style_text: str,
) -> tuple[float, float, float, float, str | None, str | None]:
    style = parse_style(style_text)
    source_anchor_pos = _parse_anchor_xy(style.get("exitX"), style.get("exitY"))
    target_anchor_pos = _parse_anchor_xy(style.get("entryX"), style.get("entryY"))
    if source_anchor_pos is not None and target_anchor_pos is not None:
        sx = float(source_shape["x"]) + float(source_shape["width"]) * source_anchor_pos[0]
        sy = float(source_shape["y"]) + float(source_shape["height"]) * source_anchor_pos[1]
        tx = float(target_shape["x"]) + float(target_shape["width"]) * target_anchor_pos[0]
        ty = float(target_shape["y"]) + float(target_shape["height"]) * target_anchor_pos[1]
        return (
            sx,
            sy,
            tx,
            ty,
            _side_from_anchor(*source_anchor_pos),
            _side_from_anchor(*target_anchor_pos),
        )

    best_anchor_pair = _best_side_anchor_pair(source_shape, target_shape, _side_anchors(source_shape), _side_anchors(target_shape))
    if best_anchor_pair is None:
        sx, sy = _shape_center(source_shape)
        tx, ty = _shape_center(target_shape)
        return sx, sy, tx, ty, None, None
    if _has_short_horizontal_stub(best_anchor_pair, source_shape, target_shape):
        vertical_source = [anchor for anchor in _side_anchors(source_shape) if anchor[1] in {0.0, 1.0}]
        vertical_target = [anchor for anchor in _side_anchors(target_shape) if anchor[1] in {0.0, 1.0}]
        vertical_pair = _best_side_anchor_pair(source_shape, target_shape, vertical_source, vertical_target)
        if vertical_pair is not None:
            best_anchor_pair = vertical_pair
    source_anchor, target_anchor = best_anchor_pair
    return (
        source_anchor[2],
        source_anchor[3],
        target_anchor[2],
        target_anchor[3],
        _side_from_anchor(source_anchor[0], source_anchor[1]),
        _side_from_anchor(target_anchor[0], target_anchor[1]),
    )


def _parse_anchor_xy(
    anchor_x: str | None,
    anchor_y: str | None,
) -> tuple[float, float] | None:
    if anchor_x is None or anchor_y is None:
        return None
    try:
        return float(anchor_x), float(anchor_y)
    except ValueError:
        return None


def _side_from_anchor(anchor_x: float, anchor_y: float) -> str | None:
    """把 draw.io 0-1 锚点坐标映射成四条边之一；落在中心或非边上返回 None。"""
    if abs(anchor_y) < 0.05:
        return "top"
    if abs(anchor_y - 1.0) < 0.05:
        return "bottom"
    if abs(anchor_x) < 0.05:
        return "left"
    if abs(anchor_x - 1.0) < 0.05:
        return "right"
    return None


def _best_side_anchor_pair(
    source_shape: dict[str, object],
    target_shape: dict[str, object],
    source_anchors: list[tuple[float, float, float, float]],
    target_anchors: list[tuple[float, float, float, float]],
) -> tuple[tuple[float, float, float, float], tuple[float, float, float, float]] | None:
    best: tuple[tuple[float, float, float, float], tuple[float, float, float, float]] | None = None
    best_distance: float | None = None
    for source_anchor in source_anchors:
        sx, sy = source_anchor[2], source_anchor[3]
        for target_anchor in target_anchors:
            tx, ty = target_anchor[2], target_anchor[3]
            distance = abs(sx - tx) + abs(sy - ty)
            if best_distance is None or distance < best_distance:
                best_distance = distance
                best = (source_anchor, target_anchor)
    return best


def _has_short_horizontal_stub(
    anchor_pair: tuple[tuple[float, float, float, float], tuple[float, float, float, float]],
    source_shape: dict[str, object],
    target_shape: dict[str, object],
) -> bool:
    source_anchor, target_anchor = anchor_pair
    if source_anchor[1] != 0.5 and target_anchor[1] != 0.5:
        return False
    horizontal_gap = abs(source_anchor[2] - target_anchor[2])
    min_width = min(float(source_shape["width"]), float(target_shape["width"]))
    return horizontal_gap < max(48.0, min_width * 0.25)


def _side_anchors(shape: dict[str, object]) -> list[tuple[float, float, float, float]]:
    x = float(shape["x"])
    y = float(shape["y"])
    width = float(shape["width"])
    height = float(shape["height"])
    return [
        (0.5, 0.0, x + width / 2, y),
        (1.0, 0.5, x + width, y + height / 2),
        (0.5, 1.0, x + width / 2, y + height),
        (0.0, 0.5, x, y + height / 2),
    ]


def render_shape(shape: dict[str, object]) -> list[str]:
    style = parse_style(str(shape["style"]))
    x = float(shape["x"])
    y = float(shape["y"])
    width = float(shape["width"])
    height = float(shape["height"])
    shape_name = style.get("shape", "")
    if shape_name == "singleArrow":
        fill = style.get("fillColor", "#ffd966")
        stroke = style.get("strokeColor", "#d6b656")
        stroke_width = style.get("strokeWidth", "1")
        points = [
            (x + width * 0.5, y),
            (x + width, y + height * 0.42),
            (x + width * 0.68, y + height * 0.42),
            (x + width * 0.68, y + height),
            (x + width * 0.32, y + height),
            (x + width * 0.32, y + height * 0.42),
            (x, y + height * 0.42),
        ]
        point_text = " ".join(f"{px},{py}" for px, py in points)
        return [f'<polygon points="{point_text}" fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"/>']
    if shape_name == "cylinder3d":
        return render_cylinder(shape, style)
    rx = 10 if style.get("rounded") == "1" else 0
    fill = style.get("fillColor", "#ffffff")
    stroke = style.get("strokeColor", "#666666")
    stroke_width = style.get("strokeWidth", "1")
    parts = [
        f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{rx}" ry="{rx}" '
        f'fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"/>'
    ]
    value = str(shape["value"]).strip()
    if value:
        rotation = style.get("rotation")
        font_color = style.get("fontColor", "#222")
        if rotation == "270":
            cx = x + width / 2
            cy = y + height / 2
            safe_value = html.escape(value)
            parts.append(
                f'<text x="{cx}" y="{cy}" text-anchor="middle" dominant-baseline="middle" '
                f'font-size="12" fill="{font_color}" transform="rotate(-90 {cx} {cy})">{safe_value}</text>'
            )
        elif rotation == "90":
            cx = x + width / 2
            cy = y + height / 2
            safe_value = html.escape(value)
            parts.append(
                f'<text x="{cx}" y="{cy}" text-anchor="middle" dominant-baseline="middle" '
                f'font-size="14" fill="{font_color}" transform="rotate(90 {cx} {cy})">{safe_value}</text>'
            )
        else:
            parts.extend(render_text_box(value, x, y, width, height, font_color))
    return parts


def render_cylinder(shape: dict[str, object], style: dict[str, str]) -> list[str]:
    x = float(shape["x"])
    y = float(shape["y"])
    width = float(shape["width"])
    height = float(shape["height"])
    fill = style.get("fillColor", "#ffffff")
    stroke = style.get("strokeColor", "#666666")
    stroke_width = style.get("strokeWidth", "1")
    ellipse_h = min(22.0, height * 0.28)
    parts = [
        f'<path d="M{x},{y + ellipse_h / 2} '
        f'C{x},{y - ellipse_h / 6} {x + width},{y - ellipse_h / 6} {x + width},{y + ellipse_h / 2} '
        f'L{x + width},{y + height - ellipse_h / 2} '
        f'C{x + width},{y + height + ellipse_h / 6} {x},{y + height + ellipse_h / 6} {x},{y + height - ellipse_h / 2} Z" '
        f'fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"/>',
        f'<ellipse cx="{x + width / 2}" cy="{y + ellipse_h / 2}" rx="{width / 2}" ry="{ellipse_h / 2}" '
        f'fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"/>',
    ]
    value = str(shape["value"]).strip()
    if value:
        parts.extend(render_text_box(value, x + 4, y + ellipse_h / 2, width - 8, height - ellipse_h / 2, style.get("fontColor", "#222")))
    return parts


def render_text_box(text: str, x: float, y: float, width: float, height: float, fill: str = "#222") -> list[str]:
    font_size = choose_font_size(text, width, height)
    lines = wrap_text(text, max(1, int((width - 12) // max(7, font_size * 0.9))))
    line_height = font_size + 4
    total_height = line_height * len(lines)
    start_y = y + (height - total_height) / 2 + font_size
    parts: list[str] = []
    for index, line in enumerate(lines):
        ty = start_y + index * line_height
        safe_line = html.escape(line)
        parts.append(
            f'<text x="{x + width / 2}" y="{ty}" text-anchor="middle" '
            f'dominant-baseline="middle" font-size="{font_size}" fill="{fill}">{safe_line}</text>'
        )
    return parts


def choose_font_size(text: str, width: float, height: float) -> int:
    for font_size in (12, 11, 10, 9):
        max_chars = max(1, int((width - 12) // max(7, font_size * 0.9)))
        lines = wrap_text(text, max_chars)
        if len(lines) * (font_size + 4) <= height - 4:
            return font_size
    return 9


def wrap_text(text: str, max_chars: int) -> list[str]:
    explicit_lines = text.splitlines() or [text]
    lines: list[str] = []
    for explicit_line in explicit_lines:
        if len(explicit_line) <= max_chars:
            lines.append(explicit_line)
            continue
        current = ""
        for char in explicit_line:
            current += char
            if len(current) >= max_chars:
                lines.append(current)
                current = ""
        if current:
            lines.append(current)
    return lines


def clean_drawio_value(value: str) -> str:
    text = html.unescape(value)
    text = text.replace("<br>", "\n").replace("<br/>", "\n").replace("<br />", "\n")
    import re

    text = re.sub(r"<[^>]+>", "", text)
    return text.strip()


def parse_style(style_text: str) -> dict[str, str]:
    style: dict[str, str] = {}
    for part in style_text.split(";"):
        if "=" not in part:
            continue
        key, value = part.split("=", 1)
        style[key] = value
    return style


if __name__ == "__main__":
    main()
