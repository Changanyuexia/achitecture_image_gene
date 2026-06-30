#!/usr/bin/env python3
from __future__ import annotations

import argparse
import html
import json
import shutil
import subprocess
from pathlib import Path


WIDTH = 1500
HEIGHT = 860
FONT = "PingFang SC, Microsoft YaHei, sans-serif"
ZONE_HEADER_H = 62
ZONE_HEADER_SAFE_Y = 132
ZONE_TOP_CORRIDOR_Y = 145

ZONE_STYLE = {
    "blue": ("#EAF3FF", "#2F80ED", "#0B5CAD"),
    "green": ("#EAF8EA", "#3F9A4D", "#168038"),
    "orange": ("#FFF0DC", "#D98200", "#D46B08"),
    "purple": ("#F2E7FA", "#8E44AD", "#7B2CBF"),
    "gray": ("#F4F6F8", "#5C6770", "#374151"),
}

NODE_STYLE = {
    "client": ("#FFFFFF", "#2F80ED"),
    "network": ("#FFFFFF", "#2F80ED"),
    "server": ("#FFFFFF", "#168038"),
    "compute": ("#FFFFFF", "#D98200"),
    "database": ("#FFFFFF", "#8E44AD"),
    "storage": ("#FFFFFF", "#8E44AD"),
    "bus": ("#FFF8E5", "#D98200"),
    "ops": ("#FFFFFF", "#5C6770"),
}

EDGE_STYLE = {
    "network": ("#1F6FEB", ""),
    "service": ("#168038", ""),
    "async": ("#D98200", "6 5"),
    "data": ("#0B7285", ""),
    "management": ("#5C6770", "5 5"),
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Render physical deployment architecture diagrams.")
    parser.add_argument("ir_path", type=Path)
    parser.add_argument("--out-dir", type=Path, default=Path("dataset_build/architecture flowchart/outputs/safety_check"))
    parser.add_argument("--run-name", default="physical_deployment_latest")
    args = parser.parse_args()

    ir = json.loads(args.ir_path.read_text(encoding="utf-8"))
    run_dir = args.out_dir / args.run_name
    run_dir.mkdir(parents=True, exist_ok=True)
    output_name = Path(args.run_name).name
    svg = render(ir)
    svg_path = run_dir / f"{output_name}.svg"
    png_path = run_dir / f"{output_name}.png"
    svg_path.write_text(svg, encoding="utf-8")
    (run_dir / "hybrid_ir.json").write_text(json.dumps(ir, ensure_ascii=False, indent=2), encoding="utf-8")
    rsvg = shutil.which("rsvg-convert") or ("/opt/homebrew/bin/rsvg-convert" if Path("/opt/homebrew/bin/rsvg-convert").exists() else "")
    if rsvg:
        subprocess.run([rsvg, str(svg_path), "-o", str(png_path)], check=True)
    print(json.dumps({"svg": str(svg_path), "png": str(png_path) if png_path.exists() else ""}, ensure_ascii=False, indent=2))


def render(ir: dict) -> str:
    zones = sorted(ir.get("zones", []), key=lambda item: item.get("order", 0))
    nodes = {node["id"]: node for node in ir.get("nodes", [])}
    zones_by_id = {zone["id"]: zone for zone in zones}
    edges = compact_edges(
        [
            edge
            for edge in ir.get("edges", [])
            if not is_explanatory_deployment_mode_edge(edge, nodes, zones_by_id)
        ]
    )
    zone_boxes = layout_zones(zones)
    node_boxes = layout_nodes(zones, nodes, zone_boxes, edges)
    routing_avoid_rects = zone_title_avoidance_rects(zones, zone_boxes)
    routing_border_rects = container_label_border_avoidance_rects(list(zone_boxes.values()))
    label_avoid_rects = zone_title_avoidance_rects(zones, zone_boxes)
    label_avoid_rects.extend((x - 8, y - 8, w + 16, h + 16) for x, y, w, h in node_boxes.values())
    occupied: list[tuple[tuple[float, float], tuple[float, float]]] = []

    parts = [
        svg_header(ir.get("title", "物理部署架构示意图")),
    ]
    for zone in zones:
        parts.append(draw_zone(zone, zone_boxes[zone["id"]]))
    for node_id, node in nodes.items():
        if node_id in node_boxes:
            parts.append(draw_node(node, node_boxes[node_id]))
    fanout_groups, grouped_edge_indexes = collect_fanout_groups(edges, node_boxes)
    for group in fanout_groups:
        parts.append(draw_fanout_group(group, node_boxes, routing_avoid_rects))
        reserve(fanout_group_points(group, node_boxes), occupied)
    routed_edges = [
        (index, edge)
        for index, edge in enumerate(edges)
        if index not in grouped_edge_indexes
        and edge.get("source") in node_boxes
        and edge.get("target") in node_boxes
    ]
    routed_edges.sort(key=lambda item: edge_route_priority(item[1], node_boxes))
    for index, edge in routed_edges:
        if index in grouped_edge_indexes:
            continue
        parts.append(draw_edge(edge, nodes, node_boxes, occupied, label_avoid_rects, routing_avoid_rects, routing_border_rects))
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def layout_zones(zones: list[dict]) -> dict[str, tuple[float, float, float, float]]:
    normal = [zone for zone in zones if zone.get("placement") != "bottom"]
    bottom = [zone for zone in zones if zone.get("placement") == "bottom"]
    left, top, gap = 34, 70, 24
    top_h = 560
    bottom_h = 145
    usable_w = WIDTH - left * 2
    col_w = (usable_w - gap * (max(1, len(normal)) - 1)) / max(1, len(normal))
    boxes: dict[str, tuple[float, float, float, float]] = {}
    for index, zone in enumerate(normal):
        boxes[zone["id"]] = (left + index * (col_w + gap), top, col_w, top_h)
    if bottom:
        y = top + top_h + 28
        for zone in bottom:
            boxes[zone["id"]] = (left, y, usable_w, bottom_h)
            y += bottom_h + 20
    return boxes


def layout_nodes(
    zones: list[dict],
    nodes: dict[str, dict],
    zone_boxes: dict[str, tuple[float, float, float, float]],
    edges: list[dict],
) -> dict[str, tuple[float, float, float, float]]:
    by_zone: dict[str, list[dict]] = {}
    for node in nodes.values():
        by_zone.setdefault(str(node.get("zone")), []).append(node)
    boxes: dict[str, tuple[float, float, float, float]] = {}
    for zone in zones:
        zone_id = zone["id"]
        zx, zy, zw, zh = zone_boxes[zone_id]
        zone_nodes = by_zone.get(zone_id, [])
        if not zone_nodes:
            continue
        if zone.get("placement") == "bottom":
            count = len(zone_nodes)
            node_w, node_h = 160, 56
            gap = (zw - 70 - count * node_w) / max(1, count - 1)
            for index, node in enumerate(zone_nodes):
                boxes[node["id"]] = (zx + 35 + index * (node_w + gap), zy + 68, node_w, node_h)
            continue
        zone_nodes = connection_aware_order(zone_nodes, boxes, edges)
        node_w = min(210, zw - 72)
        node_h = 58
        available_h = zh - 112
        gap_y = max(26, (available_h - len(zone_nodes) * node_h) / max(1, len(zone_nodes) - 1))
        start_y = zy + 82
        for index, node in enumerate(zone_nodes):
            x = zx + (zw - node_w) / 2
            y = start_y + index * (node_h + gap_y)
            boxes[node["id"]] = (x, y, node_w, node_h)
    return boxes


def connection_aware_order(
    zone_nodes: list[dict],
    placed_boxes: dict[str, tuple[float, float, float, float]],
    edges: list[dict],
) -> list[dict]:
    if not placed_boxes:
        return zone_nodes
    node_ids = {node["id"] for node in zone_nodes}
    desired: dict[str, float] = {}
    for node_id in node_ids:
        upstream_y = [
            center(placed_boxes[str(edge.get("source"))])[1]
            for edge in edges
            if edge.get("target") == node_id and edge.get("source") in placed_boxes
        ]
        if upstream_y:
            desired[node_id] = sum(upstream_y) / len(upstream_y)
    if not desired:
        return zone_nodes
    return sorted(zone_nodes, key=lambda node: (desired.get(node["id"], 10_000), zone_nodes.index(node)))


def compact_edges(edges: list[dict]) -> list[dict]:
    compacted: dict[tuple[str, str], dict] = {}
    for edge in edges:
        source = str(edge.get("source") or "")
        target = str(edge.get("target") or "")
        if not source or not target or source == target:
            continue
        reverse = (target, source)
        if reverse in compacted:
            compacted[reverse]["bidirectional"] = True
            continue
        key = (source, target)
        if key not in compacted:
            compacted[key] = dict(edge)
    return list(compacted.values())


def is_explanatory_deployment_mode_edge(edge: dict, nodes: dict[str, dict], zones_by_id: dict[str, dict]) -> bool:
    source = nodes.get(str(edge.get("source") or ""))
    target = nodes.get(str(edge.get("target") or ""))
    if not source or not target:
        return False
    target_zone = zones_by_id.get(str(target.get("zone") or ""))
    if not target_zone or target_zone.get("placement") != "bottom":
        return False
    text = " ".join(
        str(value or "")
        for value in (
            edge.get("label"),
            edge.get("evidence"),
            target.get("label"),
            target_zone.get("label"),
        )
    )
    return any(keyword in text for keyword in ("部署模式", "单机部署", "小规模", "大规模", "集群部署"))


def collect_fanout_groups(
    edges: list[dict],
    node_boxes: dict[str, tuple[float, float, float, float]],
) -> tuple[list[list[dict]], set[int]]:
    grouped: dict[tuple[str, str, str], list[tuple[int, dict]]] = {}
    for index, edge in enumerate(edges):
        source = str(edge.get("source") or "")
        target = str(edge.get("target") or "")
        if source not in node_boxes or target not in node_boxes:
            continue
        if edge.get("kind") not in {"data", "service", "network"}:
            continue
        sx, _sy, sw, _sh = node_boxes[source]
        tx, _ty, tw, _th = node_boxes[target]
        if sx + sw <= tx:
            side = "right"
        elif tx + tw <= sx:
            side = "left"
        else:
            continue
        grouped.setdefault((source, str(edge.get("kind") or ""), side), []).append((index, edge))
    groups: list[list[dict]] = []
    indexes: set[int] = set()
    for (_source, _kind, _side), items in grouped.items():
        if len(items) < 3:
            continue
        groups.append([edge for _index, edge in items])
        indexes.update(index for index, _edge in items)
    return groups, indexes


def edge_route_priority(edge: dict, node_boxes: dict[str, tuple[float, float, float, float]]) -> tuple[int, float]:
    source = str(edge.get("source"))
    target = str(edge.get("target"))
    sx, sy = center(node_boxes[source])
    tx, ty = center(node_boxes[target])
    distance = abs(tx - sx) + abs(ty - sy)
    kind_priority = {
        "network": 0,
        "service": 1,
        "async": 1,
        "data": 2,
        "management": 3,
    }.get(str(edge.get("kind") or ""), 4)
    return kind_priority, distance


def draw_fanout_group(
    group: list[dict],
    node_boxes: dict[str, tuple[float, float, float, float]],
    routing_avoid_rects: list[tuple[float, float, float, float]],
) -> str:
    trunk, branches, color, dash = fanout_geometry(group, node_boxes, routing_avoid_rects)
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    d = "M " + " L ".join(f"{round(x, 1)} {round(y, 1)}" for x, y in simplify(trunk))
    parts = [f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2"{dash_attr}/>']
    for branch in branches:
        points = " ".join(f"{round(x, 1)},{round(y, 1)}" for x, y in simplify(branch))
        parts.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2"{dash_attr} marker-end="url(#arrow)"/>')
    return "".join(parts)


def fanout_group_points(group: list[dict], node_boxes: dict[str, tuple[float, float, float, float]]) -> list[tuple[float, float]]:
    trunk, _branches, _color, _dash = fanout_geometry(group, node_boxes, [])
    return trunk


def fanout_geometry(
    group: list[dict],
    node_boxes: dict[str, tuple[float, float, float, float]],
    routing_avoid_rects: list[tuple[float, float, float, float]],
) -> tuple[list[tuple[float, float]], list[list[tuple[float, float]]], str, str]:
    source = str(group[0].get("source"))
    sx, sy, sw, sh = node_boxes[source]
    scx, scy = center(node_boxes[source])
    targets = [str(edge.get("target")) for edge in group]
    target_boxes = [node_boxes[target] for target in targets]
    kind = str(group[0].get("kind") or "service")
    color, dash = EDGE_STYLE.get(kind, ("#1F6FEB", ""))
    if all(sx + sw <= box[0] for box in target_boxes):
        target_left = min(box[0] for box in target_boxes)
        trunk_x = max(sx + sw + 26, target_left - 38)
        trunk_x = min(trunk_x, target_left - 14)
        start = (sx + sw, scy)
        target_ports = [(box[0], box[1] + box[3] / 2) for box in target_boxes]
    else:
        target_right = max(box[0] + box[2] for box in target_boxes)
        trunk_x = min(sx - 26, target_right + 38)
        trunk_x = max(trunk_x, target_right + 14)
        start = (sx, scy)
        target_ports = [(box[0] + box[2], box[1] + box[3] / 2) for box in target_boxes]
    min_y = min([start[1], *[port[1] for port in target_ports]])
    max_y = max([start[1], *[port[1] for port in target_ports]])
    min_y, max_y = safe_vertical_span(trunk_x, min_y, max_y, routing_avoid_rects)
    trunk = [(start[0], start[1]), (trunk_x, start[1]), (trunk_x, min_y), (trunk_x, max_y)]
    branches: list[list[tuple[float, float]]] = []
    for target_x, target_y in target_ports:
        branches.append([(trunk_x, target_y), (target_x, target_y)])
    return trunk, branches, color, dash


def draw_edge(
    edge: dict,
    nodes: dict[str, dict],
    node_boxes: dict[str, tuple[float, float, float, float]],
    occupied: list[tuple[tuple[float, float], tuple[float, float]]],
    label_avoid_rects: list[tuple[float, float, float, float]],
    routing_avoid_rects: list[tuple[float, float, float, float]],
    routing_border_rects: list[tuple[float, float, float, float]] | None = None,
) -> str:
    source = str(edge.get("source"))
    target = str(edge.get("target"))
    if edge.get("kind") == "data" and should_draw_data_outer_path(source, target, node_boxes):
        points_svg = draw_data_outer_path(edge, source, target, node_boxes, label_avoid_rects, routing_avoid_rects, occupied)
        return points_svg
    route_avoid_rects = (
        routing_avoid_rects
        + placed_label_rects(label_avoid_rects, node_boxes)
        + list(routing_border_rects or [])
    )
    if edge.get("kind") == "management":
        route_avoid_rects = list(route_avoid_rects)
    points = route_between(source, target, nodes, node_boxes, occupied, route_avoid_rects)
    if edge.get("kind") == "management":
        reserve(points, occupied)
        return draw_management_edge(edge, points, label_avoid_rects, occupied)
    reserve(points, occupied)
    color, dash = EDGE_STYLE.get(edge.get("kind"), ("#1F6FEB", ""))
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    marker_start = ' marker-start="url(#arrow)"' if edge.get("bidirectional") else ""
    point_text = " ".join(f"{round(x, 1)},{round(y, 1)}" for x, y in simplify(points))
    label = str(edge.get("label") or "")
    label_svg = ""
    if label:
        label_svg = draw_edge_label(label, points, color, label_avoid_rects, occupied)
    return f'<polyline points="{point_text}" fill="none" stroke="{color}" stroke-width="2"{dash_attr}{marker_start} marker-end="url(#arrow)"/>{label_svg}'


def should_draw_data_outer_path(
    source: str,
    target: str,
    node_boxes: dict[str, tuple[float, float, float, float]],
) -> bool:
    sx, sy, sw, sh = node_boxes[source]
    tx, ty, _tw, th = node_boxes[target]
    return abs(tx - (sx + sw)) > 360 and abs((sy + sh / 2) - (ty + th / 2)) > 40


def placed_label_rects(
    avoid_rects: list[tuple[float, float, float, float]],
    node_boxes: dict[str, tuple[float, float, float, float]],
) -> list[tuple[float, float, float, float]]:
    node_rects = [expand(box, 2) for box in node_boxes.values()]
    return [rect for rect in avoid_rects if not any(rects_overlap_tuple(rect, node_rect, gap=0) for node_rect in node_rects)]


def draw_data_outer_path(
    edge: dict,
    source: str,
    target: str,
    node_boxes: dict[str, tuple[float, float, float, float]],
    label_avoid_rects: list[tuple[float, float, float, float]],
    routing_avoid_rects: list[tuple[float, float, float, float]],
    occupied: list[tuple[tuple[float, float], tuple[float, float]]],
) -> str:
    sx, sy, sw, sh = node_boxes[source]
    tx, ty, tw, th = node_boxes[target]
    exit_x = sx + sw + 18
    target_y = ty + th / 2
    channel_avoid_rects = list(routing_avoid_rects)
    for node_id, box in node_boxes.items():
        if node_id not in {source, target}:
            channel_avoid_rects.append(expand(box, 2))
    outer_x = min(WIDTH - 54, tx + tw + 36)
    source_candidates = side_y_candidates(sy + sh / 2, sy, sh, prefer_up=True)
    top_candidates = safe_horizontal_channel_candidates(
        max(ZONE_HEADER_SAFE_Y, min(sy, ty) - 26),
        sx + sw,
        tx + tw,
        channel_avoid_rects,
        occupied,
    )
    candidate_paths: list[list[tuple[float, float]]] = []
    for start_y in source_candidates:
        stub = ((sx + sw, start_y), (exit_x, start_y))
        if any(same_axis_overlap(stub[0], stub[1], a, b) > 1 for a, b in occupied):
            continue
        for top_y in top_candidates:
            candidate_paths.append([
                (sx + sw, start_y),
                (exit_x, start_y),
                (exit_x, top_y),
                (outer_x, top_y),
                (outer_x, target_y),
                (tx + tw, target_y),
            ])
    if not candidate_paths:
        candidate_paths.append([
            (sx + sw, sy + sh / 2),
            (exit_x, sy + sh / 2),
            (exit_x, top_candidates[0]),
            (outer_x, top_candidates[0]),
            (outer_x, target_y),
            (tx + tw, target_y),
        ])
    obstacles = {node_id: box for node_id, box in node_boxes.items() if node_id not in {source, target}}
    points = min(
        candidate_paths,
        key=lambda item: route_cost(item, obstacles, occupied, channel_avoid_rects)
        + endpoint_center_deviation(item, node_boxes[source], node_boxes[target]) * 3.0
        + source_port_direction_penalty(item[0][1], sy + sh / 2, prefer_up=True),
    )
    d = "M " + " L ".join(f"{round(x, 1)} {round(y, 1)}" for x, y in simplify(points))
    color, _dash = EDGE_STYLE["data"]
    label = str(edge.get("label") or "")
    label_svg = ""
    if label:
        label_svg = draw_edge_label(label, points, color, label_avoid_rects, occupied + segments(simplify(points)))
    reserve(points, occupied)
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2" marker-end="url(#arrow)"/>{label_svg}'


def draw_management_edge(
    edge: dict,
    points: list[tuple[float, float]],
    label_avoid_rects: list[tuple[float, float, float, float]],
    occupied: list[tuple[tuple[float, float], tuple[float, float]]],
) -> str:
    color, dash = EDGE_STYLE["management"]
    points = simplify(points)
    d = "M " + " L ".join(f"{round(x, 1)} {round(y, 1)}" for x, y in points)
    label = str(edge.get("label") or "")
    label_svg = ""
    if label:
        label_svg = draw_edge_label(label, points, color, label_avoid_rects, occupied)
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.6" stroke-dasharray="{dash}" marker-end="url(#arrow)"/>{label_svg}'


def route_between(
    source_id: str,
    target_id: str,
    nodes: dict[str, dict],
    boxes: dict[str, tuple[float, float, float, float]],
    occupied: list[tuple[tuple[float, float], tuple[float, float]]],
    routing_avoid_rects: list[tuple[float, float, float, float]] | None = None,
) -> list[tuple[float, float]]:
    sx, sy, sw, sh = boxes[source_id]
    tx, ty, tw, th = boxes[target_id]
    scx, scy = center(boxes[source_id])
    tcx, tcy = center(boxes[target_id])
    candidates: list[list[tuple[float, float]]] = []
    source_kind = str(nodes.get(source_id, {}).get("kind") or "")
    target_kind = str(nodes.get(target_id, {}).get("kind") or "")
    if sx + sw <= tx:
        gap = tx - (sx + sw)
        source_ys = unique_numbers([scy, sy + 8, sy + 14, sy + sh - 14, sy + sh - 8])
        target_ys = unique_numbers([tcy, ty + 8, ty + 14, ty + th - 14, ty + th - 8])
        for start_y in source_ys:
            for end_y in target_ys:
                if abs(start_y - end_y) <= 8:
                    candidates.append([(sx + sw, start_y), (tx, end_y)])
        mx = (sx + sw + tx) / 2
        mid_xs = corridor_candidates_between(sx + sw, tx, mx)
        if target_kind == "bus":
            bus_entry_x = max(sx + sw + 14, tx - 18)
            candidates.append([(sx + sw, scy), (bus_entry_x, scy), (bus_entry_x, tcy), (tx, tcy)])
        for start_y in source_ys:
            for end_y in target_ys:
                if gap >= 22:
                    for mid_x in mid_xs:
                        candidates.append([(sx + sw, start_y), (mid_x, start_y), (mid_x, end_y), (tx, end_y)])
                else:
                    candidates.append([(sx + sw, start_y), (sx + sw + 14, start_y), (sx + sw + 14, end_y), (tx, end_y)])
        top_y = min(sy, ty) - 36
        bottom_y = max(sy + sh, ty + th) + 36
        candidates.append([(sx + sw, scy), (sx + sw + 28, scy), (sx + sw + 28, top_y), (tx - 28, top_y), (tx - 28, tcy), (tx, tcy)])
        candidates.append([(sx + sw, scy), (sx + sw + 28, scy), (sx + sw + 28, bottom_y), (tx - 28, bottom_y), (tx - 28, tcy), (tx, tcy)])
        if target_kind == "bus" and sy > ty:
            channel_y = (sy + ty + th) / 2
            candidates.append([(scx, sy), (scx, channel_y), (tcx, channel_y), (tcx, ty + th)])
            candidates.append([(sx + sw, scy), (tx, tcy)])
        if gap > 360:
            high_top_y = safe_horizontal_channel_y(max(ZONE_HEADER_SAFE_Y, min(sy, ty) - 285), sx + sw, tx + tw, routing_avoid_rects or [])
            outer_x2 = min(WIDTH - 54, tx + tw + 36)
            candidates.append([(sx + sw, scy), (sx + sw + 28, scy), (sx + sw + 28, high_top_y), (outer_x2, high_top_y), (outer_x2, tcy), (tx, tcy)])
    elif tx + tw <= sx:
        gap = sx - (tx + tw)
        source_ys = unique_numbers([scy, sy + 8, sy + 14, sy + sh - 14, sy + sh - 8])
        target_ys = unique_numbers([tcy, ty + 8, ty + 14, ty + th - 14, ty + th - 8])
        for start_y in source_ys:
            for end_y in target_ys:
                if abs(start_y - end_y) <= 8:
                    candidates.append([(sx, start_y), (tx + tw, end_y)])
        mx = (tx + tw + sx) / 2
        mid_xs = corridor_candidates_between(tx + tw, sx, mx)
        for start_y in source_ys:
            for end_y in target_ys:
                if gap >= 22:
                    for mid_x in mid_xs:
                        candidates.append([(sx, start_y), (mid_x, start_y), (mid_x, end_y), (tx + tw, end_y)])
                else:
                    candidates.append([(sx, start_y), (sx - 14, start_y), (sx - 14, end_y), (tx + tw, end_y)])
        top_y = min(sy, ty) - 36
        bottom_y = max(sy + sh, ty + th) + 36
        candidates.append([(sx, scy), (sx - 28, scy), (sx - 28, top_y), (tx + tw + 28, top_y), (tx + tw + 28, tcy), (tx + tw, tcy)])
        candidates.append([(sx, scy), (sx - 28, scy), (sx - 28, bottom_y), (tx + tw + 28, bottom_y), (tx + tw + 28, tcy), (tx + tw, tcy)])
        if target_kind == "bus" and sy > ty:
            channel_y = (sy + ty + th) / 2
            candidates.append([(scx, sy), (scx, channel_y), (tcx, channel_y), (tcx, ty + th)])
    elif sy > ty + th:
        corridor_x = max(sx + sw, tx + tw) + 36
        if corridor_x > WIDTH - 48:
            corridor_x = min(sx, tx) - 36
            target_port = (tx, tcy)
        else:
            target_port = (tx + tw, tcy)
        lower_y = sy - 28
        candidates.append([(scx, sy), (scx, lower_y), (corridor_x, lower_y), (corridor_x, tcy), target_port])
    if sy + sh <= ty:
        candidates.append([(scx, sy + sh), (tcx, ty)])
        my = (sy + sh + ty) / 2
        candidates.append([(scx, sy + sh), (scx, my), (tcx, my), (tcx, ty)])
        right_x = max(sx + sw, tx + tw) + 48
        left_x = max(42, min(sx, tx) - 30)
        if right_x < WIDTH - 42:
            candidates.append([(scx, sy + sh), (right_x, sy + sh), (right_x, ty), (tcx, ty)])
        if left_x < min(sx, tx) - 8:
            candidates.append([(scx, sy + sh), (left_x, sy + sh), (left_x, ty), (tcx, ty)])
        low_y = min(HEIGHT - 54, max(sy + sh, ty + th) + 44)
        candidates.append([(scx, sy + sh), (scx, low_y), (tcx, low_y), (tcx, ty)])
    elif ty + th <= sy:
        candidates.append([(scx, sy), (tcx, ty + th)])
        my = (ty + th + sy) / 2
        candidates.append([(scx, sy), (scx, my), (tcx, my), (tcx, ty + th)])
        right_x = max(sx + sw, tx + tw) + 48
        left_x = max(42, min(sx, tx) - 30)
        if right_x < WIDTH - 42:
            candidates.append([(scx, sy), (right_x, sy), (right_x, ty + th), (tcx, ty + th)])
        if left_x < min(sx, tx) - 8:
            candidates.append([(scx, sy), (left_x, sy), (left_x, ty + th), (tcx, ty + th)])
        if source_kind == "ops":
            outer_y = min(HEIGHT - 42, sy + sh + 36)
            if ty > ZONE_HEADER_SAFE_Y + 120:
                entry_y = ty + th + 12
                for channel_x in unique_numbers([tx - 36, tx + tw + 36]):
                    if channel_x < 48 or channel_x > WIDTH - 48:
                        continue
                    start = (sx + sw, scy) if channel_x >= scx else (sx, scy)
                    first_x = channel_x
                    candidates.append([
                        start,
                        (first_x, scy),
                        (first_x, entry_y),
                        (tcx, entry_y),
                        (tcx, ty + th),
                    ])
            top_exit_y = max(60, sy - 20)
            entry_y = ty + th + 18
            for channel_x in unique_numbers([
                tx - 385,
                tx - 185,
                tx - 36,
                tx + tw + 36,
                tx + tw + 185,
            ]):
                if channel_x < 18 or channel_x > WIDTH - 18:
                    continue
                candidates.append([
                    (scx, sy),
                    (scx, top_exit_y),
                    (channel_x, top_exit_y),
                    (channel_x, entry_y),
                    (tcx, entry_y),
                    (tcx, ty + th),
                ])
            for outer_x, start in [
                (18, (sx, scy)),
                (WIDTH - 18, (sx + sw, scy)),
            ]:
                candidates.append([
                    start,
                    (outer_x, scy),
                    (outer_x, entry_y),
                    (tcx, entry_y),
                    (tcx, ty + th),
                ])
            for outer_x in [18, WIDTH - 24]:
                if outer_x < tx:
                    start = (sx, scy)
                    first_x = max(outer_x, sx - 28)
                    target_port = (tx, tcy)
                else:
                    start = (sx + sw, scy)
                    first_x = min(outer_x, sx + sw + 28)
                    target_port = (tx + tw, tcy)
                candidates.append([
                    start,
                    (first_x, scy),
                    (first_x, outer_y),
                    (outer_x, outer_y),
                    (outer_x, target_port[1]),
                    target_port,
                ])
                if outer_x > sx + sw:
                    candidates.append([
                        start,
                        (outer_x, scy),
                        (outer_x, target_port[1]),
                        target_port,
                    ])
                top_channel_y = safe_horizontal_channel_y(
                    max(ZONE_HEADER_SAFE_Y, ty - 18),
                    min(outer_x, tcx),
                    max(outer_x, tcx),
                    routing_avoid_rects or [],
                    occupied,
                )
                candidates.append([
                    start,
                    (first_x, scy),
                    (first_x, outer_y),
                    (outer_x, outer_y),
                    (outer_x, top_channel_y),
                    (tcx, top_channel_y),
                    (tcx, ty),
                ])
        base_high_y = safe_horizontal_channel_y(max(ZONE_HEADER_SAFE_Y, min(sy, ty) - 48), min(sx, tx), max(sx + sw, tx + tw), routing_avoid_rects or [])
        high_lanes = unique_numbers([base_high_y, base_high_y + 24, base_high_y + 48])
        outer_right = min(WIDTH - 42, max(sx + sw, tx + tw) + 30)
        outer_left = max(42, min(sx, tx) - 30)
        for high_y in high_lanes:
            candidates.append([(scx, sy), (scx, high_y), (tcx, high_y), (tcx, ty)])
            if outer_right > max(sx + sw, tx + tw) + 8:
                candidates.append([(scx, sy), (outer_right, sy), (outer_right, high_y), (tcx, high_y), (tcx, ty)])
            if outer_left < min(sx, tx) - 8:
                candidates.append([(scx, sy), (outer_left, sy), (outer_left, high_y), (tcx, high_y), (tcx, ty)])
    if not candidates:
        candidates.append([(sx + sw, scy), (tx, tcy)])
    obstacles = {node_id: box for node_id, box in boxes.items() if node_id not in {source_id, target_id}}
    if source_kind == "ops" and target_kind == "compute" and sy > ty + th and abs(scx - tcx) > 220:
        outer_x = WIDTH - 18 if scx > tcx else 18
        start = (sx + sw, scy) if scx > tcx else (sx, scy)
        entry_y = ty + th + 18
        priority = simplify([start, (outer_x, scy), (outer_x, entry_y), (tcx, entry_y), (tcx, ty + th)])
        if not route_hits_obstacle(priority, list(obstacles.values())) and not route_crosses_occupied(priority, occupied):
            return priority
    if source_kind == "ops" and sy > ty + th:
        ops_corridor_y = max(54.0, sy - (78.0 if scx > tcx else 84.0))
        entry_y = ty + th + 18
        if scx > tcx:
            outer_x = WIDTH - 18.0
            top_y = ZONE_TOP_CORRIDOR_Y
            priority = simplify([(scx, sy), (scx, ops_corridor_y), (outer_x, ops_corridor_y), (outer_x, top_y), (tcx, top_y), (tcx, ty)])
        else:
            channel_x = min(WIDTH - 24.0, tx + tw + 14.0)
            priority = simplify([(scx, sy), (scx, ops_corridor_y), (channel_x, ops_corridor_y), (channel_x, entry_y), (tcx, entry_y), (tcx, ty + th)])
        if not route_hits_obstacle(priority, list(obstacles.values()) + list(routing_avoid_rects or [])) and not route_crosses_occupied(priority, occupied):
            return priority
        if scx < tcx:
            outer_x = WIDTH - 18.0
            top_y = ZONE_TOP_CORRIDOR_Y
            priority = simplify([(scx, sy), (scx, ops_corridor_y), (outer_x, ops_corridor_y), (outer_x, top_y), (tcx, top_y), (tcx, ty)])
            if not route_hits_obstacle(priority, list(obstacles.values()) + list(routing_avoid_rects or [])) and not route_crosses_occupied(priority, occupied):
                return priority
        page_top_y = 54.0
        target_entry_x = min(tx + tw - 22.0, max(tx + 22.0, tcx - 82.0))
        page_top_route = simplify([
            (sx + sw, scy) if scx >= tcx else (sx, scy),
            (WIDTH - 18.0 if scx >= tcx else 18.0, scy),
            (WIDTH - 18.0 if scx >= tcx else 18.0, page_top_y),
            (target_entry_x, page_top_y),
            (target_entry_x, ty),
            (tcx, ty),
        ])
        if not route_hits_obstacle(page_top_route, list(obstacles.values())) and not route_crosses_occupied(page_top_route, occupied):
            return page_top_route
    hard_avoid = list(obstacles.values()) + list(routing_avoid_rects or [])
    safe_candidates = [
        candidate
        for candidate in candidates
        if not route_hits_obstacle(candidate, hard_avoid) and not route_crosses_occupied(candidate, occupied)
    ]
    if safe_candidates:
        candidates = safe_candidates
    selected = min(
        candidates,
        key=lambda points: route_cost(points, obstacles, occupied, routing_avoid_rects or [])
        + endpoint_center_deviation(points, boxes[source_id], boxes[target_id]) * 4.0,
    )
    return reduce_redundant_outer_detour(
        selected,
        boxes[source_id],
        boxes[target_id],
        occupied,
        list(obstacles.values()) + list(routing_avoid_rects or []),
    )


def detour_route_around_avoid_rects(
    points: list[tuple[float, float]],
    avoid_rects: list[tuple[float, float, float, float]],
    margin: float = 16.0,
) -> list[tuple[float, float]]:
    routed = simplify(points)
    for _ in range(4):
        changed = False
        next_points: list[tuple[float, float]] = [routed[0]] if routed else []
        for a, b in segments(routed):
            replacement = None
            for rect in avoid_rects:
                if not segment_hits_rect(a, b, rect):
                    continue
                rx, ry, rw, rh = rect
                if abs(a[0] - b[0]) < 0.5:
                    left_x = max(18.0, rx - margin)
                    right_x = min(WIDTH - 18.0, rx + rw + margin)
                    detour_x = left_x if abs(a[0] - left_x) <= abs(a[0] - right_x) else right_x
                    replacement = [a, (detour_x, a[1]), (detour_x, b[1]), b]
                elif abs(a[1] - b[1]) < 0.5:
                    top_y = max(54.0, ry - margin)
                    bottom_y = min(HEIGHT - 18.0, ry + rh + margin)
                    detour_y = top_y if abs(a[1] - top_y) <= abs(a[1] - bottom_y) else bottom_y
                    replacement = [a, (a[0], detour_y), (b[0], detour_y), b]
                if replacement:
                    changed = True
                    break
            if replacement:
                next_points.extend(replacement[1:])
            else:
                next_points.append(b)
        routed = simplify(next_points)
        if not changed:
            break
    return routed


def reduce_redundant_outer_detour(
    points: list[tuple[float, float]],
    source_box: tuple[float, float, float, float] | None = None,
    target_box: tuple[float, float, float, float] | None = None,
    occupied: list[tuple[tuple[float, float], tuple[float, float]]] | None = None,
    obstacle_boxes: list[tuple[float, float, float, float]] | None = None,
) -> list[tuple[float, float]]:
    simplified = simplify(points)
    if len(simplified) == 4 and source_box and target_box:
        p0, p1, p2, p3 = simplified
        crosses_existing = any(orthogonal_cross(p1, p2, a, b) for a, b in occupied or [])
        sx, sy, sw, sh = source_box
        tx, ty, tw, th = target_box
        scx, scy = center(source_box)
        tcx, _tcy = center(target_box)
        if (
            crosses_existing
            and abs(p0[1] - p1[1]) < 0.5
            and abs(p1[0] - p2[0]) < 0.5
            and abs(p2[1] - p3[1]) < 0.5
            and sy > ty + th
        ):
            start = (sx, scy) if scx >= tcx else (sx + sw, scy)
            entry_y = ty + th + 18
            local_candidates = [
                start[0] - 28 if scx >= tcx else start[0] + 28,
                p1[0],
                start[0] + 28 if scx >= tcx else start[0] - 28,
                tcx - 32 if scx >= tcx else tcx + 32,
                tcx,
                tx - 185 if scx >= tcx else tx + tw + 185,
                tx - 36 if scx >= tcx else tx + tw + 36,
            ]
            for local_x in unique_numbers(local_candidates):
                candidate = simplify([start, (local_x, scy), (local_x, entry_y), (tcx, entry_y), (tcx, ty + th)])
                if not route_hits_obstacle(candidate, obstacle_boxes or []) and not route_crosses_occupied(candidate, occupied or []):
                    return candidate
    if len(simplified) != 7:
        return simplified
    p0, p1, p2, p3, p4, p5, p6 = simplified
    if (
        abs(p0[1] - p1[1]) < 0.5
        and abs(p1[0] - p2[0]) < 0.5
        and abs(p2[1] - p3[1]) < 0.5
        and abs(p3[0] - p4[0]) < 0.5
        and abs(p4[1] - p5[1]) < 0.5
        and abs(p5[0] - p6[0]) < 0.5
        and abs(p3[0] - p1[0]) <= 28
        and abs(p3[0] - p0[0]) <= 80
    ):
        return simplify([p0, (p3[0], p0[1]), p4, p5, p6])
    if (
        abs(p0[1] - p1[1]) < 0.5
        and abs(p1[0] - p2[0]) < 0.5
        and abs(p2[1] - p3[1]) < 0.5
        and abs(p3[0] - p4[0]) < 0.5
        and abs(p4[1] - p5[1]) < 0.5
        and abs(p5[0] - p6[0]) < 0.5
        and abs(p3[0] - p1[0]) > 160
        and (
            ((p5[0] < p0[0] and p3[0] > p0[0]) or (p5[0] > p0[0] and p3[0] < p0[0]))
            or abs(p1[0] - p5[0]) < abs(p3[0] - p5[0])
        )
    ):
        return simplify([p0, p1, (p1[0], p4[1]), p5, p6])
    return simplified


def route_hits_obstacle(
    points: list[tuple[float, float]],
    obstacle_boxes: list[tuple[float, float, float, float]],
) -> bool:
    for a, b in segments(simplify(points)):
        for box in obstacle_boxes:
            if segment_hits_rect(a, b, expand(box, 7)):
                return True
    return False


def route_crosses_occupied(
    points: list[tuple[float, float]],
    occupied_segments: list[tuple[tuple[float, float], tuple[float, float]]],
) -> bool:
    for a, b in segments(simplify(points)):
        for other_a, other_b in occupied_segments:
            if orthogonal_cross(a, b, other_a, other_b):
                return True
            if same_axis_overlap(a, b, other_a, other_b) > 8:
                return True
    return False


def route_cost(
    points: list[tuple[float, float]],
    obstacles: dict[str, tuple[float, float, float, float]],
    occupied: list[tuple[tuple[float, float], tuple[float, float]]],
    routing_avoid_rects: list[tuple[float, float, float, float]] | None = None,
) -> float:
    points = simplify(points)
    bend_count = max(0, len(points) - 2)
    cost = length(points) * 0.015 + bend_count * 10
    if bend_count >= 5:
        cost += (bend_count - 4) * 12000
    if points:
        first, last = points[0], points[-1]
        if len(points) > 2 and abs(first[1] - last[1]) <= 8:
            cost += 120
        if len(points) == 2:
            cost -= 28
        if len(points) > 2 and (first[0] != last[0] and first[1] != last[1]):
            cost += 10
    for a, b in segments(points):
        if a[0] != b[0] and a[1] != b[1]:
            cost += 20000
        for box in obstacles.values():
            if segment_hits_rect(a, b, expand(box, 7)):
                cost += 12000
        for box in routing_avoid_rects or []:
            if segment_hits_rect(a, b, box):
                cost += 160000
        for oa, ob in occupied:
            if same_axis_overlap(a, b, oa, ob) > 1:
                cost += 90000 + same_axis_overlap(a, b, oa, ob) * 300
            elif orthogonal_cross(a, b, oa, ob):
                cost += 7000
    return cost


def endpoint_center_deviation(
    points: list[tuple[float, float]],
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
) -> float:
    points = simplify(points)
    if len(points) < 2:
        return 0
    start, end = points[0], points[-1]
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    scx, scy = center(source_box)
    tcx, tcy = center(target_box)
    source_side = nearest_side(start, source_box)
    target_side = nearest_side(end, target_box)
    source_center = {
        "left": (sx, scy),
        "right": (sx + sw, scy),
        "top": (scx, sy),
        "bottom": (scx, sy + sh),
    }[source_side]
    target_center = {
        "left": (tx, tcy),
        "right": (tx + tw, tcy),
        "top": (tcx, ty),
        "bottom": (tcx, ty + th),
    }[target_side]
    return abs(start[0] - source_center[0]) + abs(start[1] - source_center[1]) + abs(end[0] - target_center[0]) + abs(end[1] - target_center[1])


def available_side_y(
    side_x: float,
    preferred_y: float,
    box_y: float,
    box_h: float,
    stub_x: float,
    occupied: list[tuple[tuple[float, float], tuple[float, float]]],
) -> float:
    candidates = unique_numbers([
        preferred_y,
        preferred_y + 20,
        preferred_y - 20,
        box_y + box_h - 12,
        box_y + 12,
        preferred_y + 28,
        preferred_y - 28,
    ])
    for candidate in candidates:
        candidate = min(box_y + box_h - 10, max(box_y + 10, candidate))
        stub = ((side_x, candidate), (stub_x, candidate))
        if not any(same_axis_overlap(stub[0], stub[1], a, b) > 1 for a, b in occupied):
            return candidate
    return preferred_y


def side_y_candidates(preferred_y: float, box_y: float, box_h: float, prefer_up: bool = False) -> list[float]:
    upper = [preferred_y - 20, preferred_y - 28, box_y + 12]
    lower = [preferred_y + 20, preferred_y + 28, box_y + box_h - 12]
    ordered = [preferred_y, *(upper if prefer_up else lower), *(lower if prefer_up else upper)]
    return unique_numbers([min(box_y + box_h - 10, max(box_y + 10, value)) for value in ordered])


def safe_horizontal_channel_candidates(
    preferred_y: float,
    x1: float,
    x2: float,
    avoid_rects: list[tuple[float, float, float, float]],
    occupied_segments: list[tuple[tuple[float, float], tuple[float, float]]] | None = None,
) -> list[float]:
    lo, hi = sorted((x1, x2))
    candidates = unique_numbers([
        preferred_y,
        ZONE_HEADER_SAFE_Y,
        ZONE_HEADER_SAFE_Y + 14,
        ZONE_TOP_CORRIDOR_Y,
        max(ZONE_HEADER_SAFE_Y, preferred_y - 18),
        preferred_y + 18,
        max(ZONE_HEADER_SAFE_Y, preferred_y - 32),
        preferred_y + 32,
        max(ZONE_HEADER_SAFE_Y, preferred_y - 48),
        preferred_y + 48,
        max(ZONE_HEADER_SAFE_Y, preferred_y - 64),
        preferred_y + 64,
        max(ZONE_HEADER_SAFE_Y, preferred_y - 88),
        preferred_y + 88,
        max(ZONE_HEADER_SAFE_Y, preferred_y - 128),
        preferred_y + 128,
    ])
    valid: list[float] = []
    for candidate in candidates:
        if any(segment_hits_rect((lo, candidate), (hi, candidate), expand(rect, 3)) for rect in avoid_rects):
            continue
        if any(orthogonal_cross((lo, candidate), (hi, candidate), a, b) for a, b in occupied_segments or []):
            continue
        valid.append(candidate)
    return valid or [max(candidates)]


def source_port_direction_penalty(start_y: float, center_y: float, prefer_up: bool) -> float:
    if prefer_up and start_y > center_y + 1:
        return 160
    if not prefer_up and start_y < center_y - 1:
        return 160
    return 0


def nearest_side(point: tuple[float, float], box: tuple[float, float, float, float]) -> str:
    x, y, w, h = box
    px, py = point
    distances = {
        "left": abs(px - x),
        "right": abs(px - (x + w)),
        "top": abs(py - y),
        "bottom": abs(py - (y + h)),
    }
    return min(distances, key=distances.get)


def unique_numbers(values: list[float]) -> list[float]:
    result: list[float] = []
    for value in values:
        rounded = round(value, 1)
        if all(abs(rounded - current) > 1 for current in result):
            result.append(rounded)
    return result


def corridor_candidates_between(left: float, right: float, preferred: float) -> list[float]:
    lo, hi = sorted((left, right))
    span = hi - lo
    offsets = [0, -24, 24, -48, 48, -72, 72]
    candidates = [preferred + offset for offset in offsets]
    if span >= 80:
        candidates.extend([lo + 24, hi - 24])
    return unique_numbers([min(hi - 10, max(lo + 10, value)) for value in candidates])


def draw_zone(zone: dict, box: tuple[float, float, float, float]) -> str:
    x, y, w, h = box
    fill, stroke, title = ZONE_STYLE.get(zone.get("color"), ZONE_STYLE["gray"])
    return "\n".join([
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{stroke}" stroke-width="2" rx="8"/>',
        f'<text x="{x + w / 2}" y="{y + 34}" text-anchor="middle" font-size="22" font-weight="700" font-family="{FONT}" fill="{title}">{esc(zone.get("label", ""))}</text>',
    ])


def draw_node(node: dict, box: tuple[float, float, float, float]) -> str:
    x, y, w, h = box
    fill, stroke = NODE_STYLE.get(node.get("kind"), ("#FFFFFF", "#1F6FEB"))
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{stroke}" stroke-width="2" rx="7"/>'
        f'{wrapped_text(str(node.get("label") or ""), x + w / 2, y + h / 2, 15, 9)}'
    )


def wrapped_text(text: str, cx: float, cy: float, font_size: int, max_chars: int) -> str:
    lines = [text[i:i + max_chars] for i in range(0, len(text), max_chars)] or [""]
    if len(lines) > 2:
        lines = [lines[0], lines[1][: max(1, max_chars - 1)] + "…"]
    start = cy - (len(lines) - 1) * font_size * 0.62
    return "".join(
        f'<text x="{cx}" y="{start + index * font_size * 1.24}" text-anchor="middle" dominant-baseline="middle" '
        f'font-size="{font_size}" font-family="{FONT}" fill="#202A33">{esc(line)}</text>'
        for index, line in enumerate(lines)
    )


def svg_header(title: str) -> str:
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}">',
        "<defs>",
        '<marker id="arrow" markerWidth="6" markerHeight="6" refX="5.4" refY="2.5" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L0,5 L5.4,2.5 z" fill="#1F6FEB"/></marker>',
        "</defs>",
        '<rect x="0" y="0" width="100%" height="100%" fill="#ffffff"/>',
        f'<text x="{WIDTH / 2}" y="38" text-anchor="middle" font-size="26" font-weight="700" font-family="{FONT}" fill="#111827">{esc(title)}</text>',
    ])


def label_position(label: str, points: list[tuple[float, float]]) -> tuple[float, float]:
    points = simplify(points)
    if len(points) < 2:
        return points[0]
    width = len(label) * 10.4 + 16
    for a, b in segments(points):
        length_value = abs(b[0] - a[0]) + abs(b[1] - a[1])
        if abs(a[1] - b[1]) <= 0.5 and length_value >= 12:
            direction = 1 if b[0] >= a[0] else -1
            source_gap = 6 if length_value > width + 60 else 14
            anchor_x = a[0] + direction * (width / 2 + source_gap)
            if length_value < width + 12:
                anchor_x = b[0] + direction * (width / 2 + 10)
            elif length_value >= width + 28:
                x1, x2 = sorted((a[0], b[0]))
                anchor_x = min(x2 - width / 2 - 6, max(x1 + width / 2 + 6, anchor_x))
            return anchor_x, a[1] - 9
    best = max(segments(points), key=lambda item: abs(item[1][0] - item[0][0]) + abs(item[1][1] - item[0][1]))
    return (best[0][0] + best[1][0]) / 2, (best[0][1] + best[1][1]) / 2 - 7


def draw_edge_label(
    label: str,
    points: list[tuple[float, float]],
    color: str,
    avoid_rects: list[tuple[float, float, float, float]],
    occupied: list[tuple[tuple[float, float], tuple[float, float]]] | None = None,
) -> str:
    lx, ly = safe_label_position(label, points, avoid_rects, occupied or [])
    width = len(label) * 10.4 + 16
    avoid_rects.append((lx - width / 2, ly - 15, width, 20))
    return (
        f'<rect class="edge-label-bg" x="{lx - width / 2}" y="{ly - 15}" width="{width}" height="20" '
        f'fill="#ffffff" opacity="0.86" rx="3"/>'
        f'<text class="edge-label-text" x="{lx}" y="{ly}" text-anchor="middle" font-size="11" font-family="{FONT}" fill="{color}">{esc(label)}</text>'
    )


def safe_label_position(
    label: str,
    points: list[tuple[float, float]],
    avoid_rects: list[tuple[float, float, float, float]],
    occupied: list[tuple[tuple[float, float], tuple[float, float]]],
) -> tuple[float, float]:
    base_x, base_y = label_position(label, points)
    width = len(label) * 10.4 + 16
    candidates = [(base_x, base_y)]
    for offset in [22, -22, 34, -34, 46, -46, 64, -64, 82, -82]:
        candidates.append((base_x, base_y + offset))
    for offset in [28, -28, 48, -48]:
        candidates.append((base_x + offset, base_y))
    for offset in [72, -72, 104, -104, 136, -136, 176, -176, 220, -220]:
        candidates.append((base_x + offset, base_y))
    for dx in [72, -72, 104, -104, 136, -136, 176, -176, 220, -220]:
        for dy in [22, -22, 34, -34, 46, -46, 64, -64, 82, -82]:
            candidates.append((base_x + dx, base_y + dy))
    for dx in [-6, 6, -12, 12, -18, 18, -26, 26, -34, 34]:
        candidates.append((base_x + dx, base_y))
        candidates.append((base_x + dx, base_y - 22))
        candidates.append((base_x + dx, base_y + 22))
    for x, y in sorted(unique_points(candidates), key=lambda item: abs(item[0] - base_x) + abs(item[1] - base_y)):
        x = min(WIDTH - width / 2 - 12, max(width / 2 + 12, x))
        y = min(HEIGHT - 24, max(60, y))
        rect = (x - width / 2, y - 15, width, 20)
        if any(rects_overlap_tuple(rect, avoid, gap=3) for avoid in avoid_rects):
            continue
        if any(segment_hits_rect(a, b, expand(rect, 2)) for a, b in segments(simplify(points))):
            continue
        if any(segment_hits_rect(a, b, expand(rect, 2)) for a, b in occupied):
            continue
        return x, y
    for dx in range(-260, 281, 40):
        for dy in range(-140, 161, 28):
            x = min(WIDTH - width / 2 - 12, max(width / 2 + 12, base_x + dx))
            y = min(HEIGHT - 24, max(60, base_y + dy))
            rect = (x - width / 2, y - 15, width, 20)
            if any(rects_overlap_tuple(rect, avoid, gap=3) for avoid in avoid_rects):
                continue
            if any(segment_hits_rect(a, b, expand(rect, 2)) for a, b in segments(simplify(points))):
                continue
            if any(segment_hits_rect(a, b, expand(rect, 2)) for a, b in occupied):
                continue
            return x, y
    return base_x, base_y


def label_avoidance_rects(boxes: list[tuple[float, float, float, float]]) -> list[tuple[float, float, float, float]]:
    avoid: list[tuple[float, float, float, float]] = []
    border = 20
    for x, y, w, h in boxes:
        avoid.append((x, y, w, min(58, h)))
        avoid.append((x - border / 2, y, border, h))
        avoid.append((x + w - border / 2, y, border, h))
        avoid.append((x, y - border / 2, w, border))
        avoid.append((x, y + h - border / 2, w, border))
    return avoid


def zone_header_avoidance_rects(boxes: list[tuple[float, float, float, float]]) -> list[tuple[float, float, float, float]]:
    return [(x + 8, y + 8, max(0, w - 16), min(ZONE_HEADER_H, h - 16)) for x, y, w, h in boxes]


def zone_title_avoidance_rects(
    zones: list[dict],
    zone_boxes: dict[str, tuple[float, float, float, float]],
) -> list[tuple[float, float, float, float]]:
    avoid: list[tuple[float, float, float, float]] = []
    for zone in zones:
        box = zone_boxes.get(str(zone.get("id")))
        if not box:
            continue
        x, y, w, h = box
        if zone.get("placement") == "bottom":
            label = str(zone.get("label") or "")
            text_w = len(label) * 13.0 + 28
            avoid.append((x + w / 2 - text_w / 2, y + 10, text_w, 34))
        else:
            avoid.append((x + 8, y + 8, max(0, w - 16), min(ZONE_HEADER_H, h - 16)))
    return avoid


def container_label_border_avoidance_rects(boxes: list[tuple[float, float, float, float]]) -> list[tuple[float, float, float, float]]:
    avoid: list[tuple[float, float, float, float]] = []
    border_w = 10
    for x, y, w, h in boxes:
        avoid.append((x, y - border_w / 2, w, border_w))
        avoid.append((x, y + h - border_w / 2, w, border_w))
        avoid.append((x - border_w / 2, y, border_w, h))
        avoid.append((x + w - border_w / 2, y, border_w, h))
    return avoid


def safe_horizontal_channel_y(
    preferred_y: float,
    x1: float,
    x2: float,
    avoid_rects: list[tuple[float, float, float, float]],
    occupied_segments: list[tuple[tuple[float, float], tuple[float, float]]] | None = None,
) -> float:
    lo, hi = sorted((x1, x2))
    candidates = unique_numbers([
        preferred_y,
        ZONE_HEADER_SAFE_Y,
        ZONE_HEADER_SAFE_Y + 14,
        ZONE_TOP_CORRIDOR_Y,
        max(ZONE_HEADER_SAFE_Y, preferred_y - 18),
        preferred_y + 18,
        max(ZONE_HEADER_SAFE_Y, preferred_y - 32),
        preferred_y + 32,
        max(ZONE_HEADER_SAFE_Y, preferred_y - 48),
        preferred_y + 48,
        max(ZONE_HEADER_SAFE_Y, preferred_y - 64),
        preferred_y + 64,
        max(ZONE_HEADER_SAFE_Y, preferred_y - 88),
        preferred_y + 88,
        max(ZONE_HEADER_SAFE_Y, preferred_y - 128),
        preferred_y + 128,
    ])
    for candidate in candidates:
        if not any(segment_hits_rect((lo, candidate), (hi, candidate), expand(rect, 3)) for rect in avoid_rects):
            if not any(orthogonal_cross((lo, candidate), (hi, candidate), a, b) for a, b in occupied_segments or []):
                return candidate
    return max(candidates)


def safe_vertical_span(
    x: float,
    min_y: float,
    max_y: float,
    avoid_rects: list[tuple[float, float, float, float]],
) -> tuple[float, float]:
    safe_min = min_y
    safe_max = max_y
    for rect in avoid_rects:
        if segment_hits_rect((x, safe_min), (x, safe_max), expand(rect, 3)):
            _rx, ry, _rw, rh = rect
            if safe_min < ry + rh:
                safe_min = ry + rh + 8
            if safe_max < safe_min:
                safe_max = safe_min
    return safe_min, safe_max


def rects_overlap_tuple(
    a: tuple[float, float, float, float],
    b: tuple[float, float, float, float],
    gap: float = 0,
) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (
        ax + aw + gap <= bx
        or bx + bw + gap <= ax
        or ay + ah + gap <= by
        or by + bh + gap <= ay
    )


def unique_points(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    result: list[tuple[float, float]] = []
    for x, y in points:
        point = (round(x, 1), round(y, 1))
        if point not in result:
            result.append(point)
    return result


def reserve(points: list[tuple[float, float]], occupied: list[tuple[tuple[float, float], tuple[float, float]]]) -> None:
    occupied.extend(segments(simplify(points)))


def simplify(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    cleaned: list[tuple[float, float]] = []
    for point in points:
        if not cleaned or cleaned[-1] != point:
            cleaned.append(point)
    changed = True
    while changed and len(cleaned) >= 3:
        changed = False
        next_points = [cleaned[0]]
        for index in range(1, len(cleaned) - 1):
            a, b, c = next_points[-1], cleaned[index], cleaned[index + 1]
            if (a[0] == b[0] == c[0]) or (a[1] == b[1] == c[1]):
                changed = True
                continue
            next_points.append(b)
        next_points.append(cleaned[-1])
        cleaned = next_points
    return cleaned


def segments(points: list[tuple[float, float]]) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    return list(zip(points, points[1:]))


def length(points: list[tuple[float, float]]) -> float:
    return sum(abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in segments(points))


def center(box: tuple[float, float, float, float]) -> tuple[float, float]:
    x, y, w, h = box
    return x + w / 2, y + h / 2


def expand(box: tuple[float, float, float, float], pad: float) -> tuple[float, float, float, float]:
    x, y, w, h = box
    return x - pad, y - pad, w + pad * 2, h + pad * 2


def segment_hits_rect(a: tuple[float, float], b: tuple[float, float], box: tuple[float, float, float, float]) -> bool:
    x, y, w, h = box
    if a[0] == b[0]:
        y1, y2 = sorted((a[1], b[1]))
        return x <= a[0] <= x + w and y1 < y + h and y2 > y
    if a[1] == b[1]:
        x1, x2 = sorted((a[0], b[0]))
        return y <= a[1] <= y + h and x1 < x + w and x2 > x
    return True


def same_axis_overlap(a1: tuple[float, float], a2: tuple[float, float], b1: tuple[float, float], b2: tuple[float, float]) -> float:
    tolerance = 2.5
    if abs(a1[1] - a2[1]) <= tolerance and abs(b1[1] - b2[1]) <= tolerance and abs(a1[1] - b1[1]) <= tolerance:
        a_min, a_max = sorted((a1[0], a2[0]))
        b_min, b_max = sorted((b1[0], b2[0]))
        return max(0, min(a_max, b_max) - max(a_min, b_min))
    if abs(a1[0] - a2[0]) <= tolerance and abs(b1[0] - b2[0]) <= tolerance and abs(a1[0] - b1[0]) <= tolerance:
        a_min, a_max = sorted((a1[1], a2[1]))
        b_min, b_max = sorted((b1[1], b2[1]))
        return max(0, min(a_max, b_max) - max(a_min, b_min))
    return 0


def orthogonal_cross(a1: tuple[float, float], a2: tuple[float, float], b1: tuple[float, float], b2: tuple[float, float]) -> bool:
    if a1[1] == a2[1] and b1[0] == b2[0]:
        ax1, ax2 = sorted((a1[0], a2[0]))
        by1, by2 = sorted((b1[1], b2[1]))
        return ax1 < b1[0] < ax2 and by1 < a1[1] < by2
    if a1[0] == a2[0] and b1[1] == b2[1]:
        ay1, ay2 = sorted((a1[1], a2[1]))
        bx1, bx2 = sorted((b1[0], b2[0]))
        return ay1 < b1[1] < ay2 and bx1 < a1[0] < bx2
    return False


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


if __name__ == "__main__":
    main()
