#!/usr/bin/env python3
from __future__ import annotations

import argparse
import html
import itertools
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


WIDTH = 1500
HEIGHT = 760
MARGIN = 24
LANE_GAP = 42
LANE_Y = 36
LANE_H = 500
BUS_Y = 566
BUS_H = 58

MODULE_STYLE = {
    "blue": {
        "section_fill": "#d9e8fb",
        "section_stroke": "#6c8ebf",
        "card_fill": "#ffffff",
        "card_stroke": "#6c8ebf",
        "title_color": "#0B5CAD",
    },
    "green": {
        "section_fill": "#d5f5d1",
        "section_stroke": "#6aa84f",
        "card_fill": "#ffffff",
        "card_stroke": "#6aa84f",
        "title_color": "#168038",
    },
    "orange": {
        "section_fill": "#ffe6cc",
        "section_stroke": "#d79b00",
        "card_fill": "#ffffff",
        "card_stroke": "#d79b00",
        "title_color": "#d79b00",
    },
    "purple": {
        "section_fill": "#eed7f7",
        "section_stroke": "#8e44ad",
        "card_fill": "#ffffff",
        "card_stroke": "#8e44ad",
        "title_color": "#8e44ad",
    },
    "dark": {
        "section_fill": "#2F3E46",
        "section_stroke": "#2F3E46",
        "card_fill": "#2F3E46",
        "card_stroke": "#2F3E46",
        "title_color": "#ffffff",
    },
}

LANE_STYLE = {
    key: (value["section_fill"], value["section_stroke"], value["title_color"])
    for key, value in MODULE_STYLE.items()
}

NODE_STYLE = {
    "process": ("#F8FBFF", "#1D7FE2"),
    "component": ("#DDF2FF", "#1D7FE2"),
    "loop": ("#DFF5DF", "#168038"),
    "control": ("#FFF3C4", "#F08A00"),
    "data_store": ("#DFF5DF", "#168038"),
    "output": ("#D8E9FF", "#1357A8"),
    "external": ("#EEF2F4", "#607D8B"),
    "bus": ("#2F3E46", "#2F3E46"),
}

EDGE_STYLE = {
    "flow": ("#1F6FEB", ""),
    "loop": ("#168038", ""),
    "control": ("#E08100", ""),
    "data": ("#0B7285", ""),
    "cross_container": ("#6F42C1", "6 5"),
    "feedback": ("#B000B5", "6 5"),
}

def main() -> None:
    parser = argparse.ArgumentParser(description="Render architecture flowchart with fixed swimlane template constraints.")
    parser.add_argument("ir_path", type=Path)
    parser.add_argument("--out-dir", type=Path, default=Path("dataset_build/architecture flowchart/outputs"))
    parser.add_argument("--run-name", default="")
    parser.add_argument("--layout-engine", choices=["auto", "template", "elk"], default="auto")
    args = parser.parse_args()

    ir = json.loads(args.ir_path.read_text(encoding="utf-8"))
    run_name = args.run_name or args.ir_path.stem
    out_dir = args.out_dir / run_name
    out_dir.mkdir(parents=True, exist_ok=True)
    output_base = safe_filename(run_name or ir.get("title") or args.ir_path.stem)

    validation = validate_ir(ir)
    svg = render_svg(ir, layout_engine=args.layout_engine)
    svg_path = out_dir / f"{output_base}.svg"
    png_path = out_dir / f"{output_base}.png"
    svg_path.write_text(svg, encoding="utf-8")
    (out_dir / "hybrid_ir.json").write_text(json.dumps(ir, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2), encoding="utf-8")

    rsvg = shutil.which("rsvg-convert") or ("/opt/homebrew/bin/rsvg-convert" if Path("/opt/homebrew/bin/rsvg-convert").exists() else "")
    if rsvg:
        subprocess.run([rsvg, str(svg_path), "-o", str(png_path)], check=True)

    print(json.dumps({
        "run_dir": str(out_dir),
        "validation": validation,
        "svg": str(svg_path),
        "png": str(png_path) if png_path.exists() else "",
    }, ensure_ascii=False, indent=2))


def validate_ir(ir: dict) -> dict:
    containers = {c.get("id") for c in ir.get("containers", [])}
    nodes = {n.get("id") for n in ir.get("nodes", [])}
    errors = []
    for node in ir.get("nodes", []):
        if node.get("container") not in containers:
            errors.append(f"node_container_not_found:{node.get('id')}")
    for edge in ir.get("edges", []):
        if edge.get("source") not in nodes:
            errors.append(f"edge_source_not_found:{edge.get('source')}")
        if edge.get("target") not in nodes:
            errors.append(f"edge_target_not_found:{edge.get('target')}")
    return {"passed": not errors, "errors": errors, "node_count": len(nodes), "edge_count": len(ir.get("edges", []))}


def render_svg(ir: dict, layout_engine: str = "auto") -> str:
    if is_sequence_like_diagram(ir):
        return render_uml_sequence_svg(ir)
    profile = infer_profile(ir)
    if ir.get("layout_profile") == "compound_swimlane":
        return render_compound_swimlane_svg(ir)
    if profile == "external_interface":
        return render_external_interface_svg(ir)
    if profile == "internal_interface":
        return render_internal_interface_svg(ir)
    if profile == "dfd":
        return render_dfd_svg(ir)
    return render_swimlane_svg(ir, layout_engine=layout_engine)


def infer_profile(ir: dict) -> str:
    """Choose a layout profile by diagram type, not by domain-specific labels."""
    title = str(ir.get("title", ""))
    if "外部接口" in title:
        return "external_interface"
    if "内部接口" in title:
        return "internal_interface"
    if "数据流程" in title or "DFD" in title.upper():
        return "dfd"
    return "swimlane"


def render_uml_sequence_svg(ir: dict) -> str:
    participants = [c for c in ir.get("containers", []) if c.get("kind") == "swimlane"]
    if not participants:
        return render_swimlane_svg(ir)

    nodes = {node.get("id"): node for node in ir.get("nodes", [])}
    lane_by_container = {c.get("id"): index for index, c in enumerate(participants)}
    messages: list[dict] = []
    for edge in ir.get("edges", []):
        source_node = nodes.get(edge.get("source"), {})
        target_node = nodes.get(edge.get("target"), {})
        source_container = source_node.get("container")
        target_container = target_node.get("container")
        if source_container not in lane_by_container or target_container not in lane_by_container:
            continue
        if source_container == target_container:
            continue
        messages.append({
            **edge,
            "source_container": source_container,
            "target_container": target_container,
        })

    width = max(WIDTH, 220 + len(participants) * 190)
    top_y = 54
    header_w = 142
    header_h = 46
    lifeline_top = top_y + header_h
    row_gap = 48
    message_start_y = lifeline_top + 34
    bottom_y = message_start_y + max(8, len(messages)) * row_gap + 58
    height = max(HEIGHT, bottom_y + 36)
    left = 120
    right = width - 120
    gap = (right - left) / max(1, len(participants) - 1)
    x_by_container = {
        participant.get("id"): left + index * gap
        for index, participant in enumerate(participants)
    }

    parts = svg_header(width, height, ir.get("title", "模块交互时序图"))
    parts.append(f'<rect x="0" y="36" width="{width}" height="{height - 36}" fill="#ffffff"/>')

    for index, participant in enumerate(participants):
        x = x_by_container[participant.get("id")]
        style = module_style_for_container(participant, index)
        header_x = x - header_w / 2
        parts.append(
            f'<rect x="{header_x}" y="{top_y}" width="{header_w}" height="{header_h}" '
            f'fill="{style["section_fill"]}" stroke="#333333" stroke-width="1.2"/>'
        )
        parts.append(
            f'<text x="{x}" y="{top_y + 29}" text-anchor="middle" font-size="13" '
            f'font-family="PingFang SC, Microsoft YaHei, sans-serif" font-weight="700" '
            f'fill="{style["title_color"]}">{esc(participant.get("label", ""))}</text>'
        )
        parts.append(
            f'<line x1="{x}" y1="{lifeline_top}" x2="{x}" y2="{bottom_y}" '
            f'stroke="#333333" stroke-width="1.1" stroke-dasharray="6 5"/>'
        )

    for index, message in enumerate(messages):
        y = message_start_y + index * row_gap
        source_container = message["source_container"]
        target_container = message["target_container"]
        x1 = x_by_container[source_container]
        x2 = x_by_container[target_container]
        is_return = message.get("kind") == "feedback" or lane_by_container[target_container] < lane_by_container[source_container]
        dash_attr = ' stroke-dasharray="4 4"' if is_return else ""
        label = str(message.get("label") or nodes.get(message.get("target"), {}).get("label") or "")
        label = label if len(label) <= 18 else label[:17] + "…"
        parts.append(
            f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" '
            f'stroke="#111111" stroke-width="1.2"{dash_attr} marker-end="url(#arrow-black-sequence)"/>'
        )
        if label:
            parts.append(
                f'<text x="{(x1 + x2) / 2}" y="{y - 8}" text-anchor="middle" font-size="12" '
                f'font-family="PingFang SC, Microsoft YaHei, sans-serif" fill="#111111">{esc(label)}</text>'
            )

    parts.append("</svg>")
    return "\n".join(parts)


def render_compound_swimlane_svg(ir: dict) -> str:
    lanes = [c for c in ir.get("containers", []) if c.get("kind") == "swimlane"]
    nodes = {node["id"]: node for node in ir.get("nodes", [])}
    container_styles = module_styles_by_container(ir.get("containers", []))
    layout = build_layout(max(1, len(lanes)))
    lane_by_container = lane_index_by_container(lanes)
    pos = compound_positions(ir, layout, lane_by_container)
    groups = ir.get("layout", {}).get("groups", [])
    enforce_group_label_clearance(pos, groups, lane_by_container, layout)
    node_group = {
        node_id: group.get("id")
        for group in groups
        for node_id in group.get("nodes", [])
    }
    hidden_edges = {
        (item.get("source"), item.get("target"))
        for item in ir.get("layout", {}).get("hidden_edges", [])
    }
    parts = svg_header(WIDTH, HEIGHT, ir.get("title", "架构流程图"))

    for idx, lane in enumerate(lanes):
        x = lane_x(idx, layout)
        style = container_styles.get(str(lane.get("id")), module_style_for_container(lane, idx))
        fill, stroke, title_color = style["section_fill"], style["section_stroke"], style["title_color"]
        lane_w = layout["lane_w"]
        parts.append(f'<rect x="{x}" y="{LANE_Y}" width="{lane_w}" height="{LANE_H}" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="2"/>')
        parts.append(f'<rect x="{x}" y="{LANE_Y}" width="{lane_w}" height="42" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="2"/>')
        parts.append(f'<text x="{x + lane_w / 2}" y="{LANE_Y + 27}" text-anchor="middle" font-size="16" font-family="PingFang SC, Microsoft YaHei, sans-serif" font-weight="700" fill="{title_color}">{esc(lane.get("label", ""))}</text>')

    for group in groups:
        lane_index = lane_by_container.get(group.get("container"), 0)
        box = local_layout_box(group.get("box", []), lane_index, layout)
        parts.append(draw_compound_group(group, box, with_label=False))
    group_boxes_by_container: dict[str, list[tuple[float, float, float, float]]] = {}
    for group in groups:
        group_box = local_layout_box(group.get("box", []), lane_by_container.get(group.get("container"), 0), layout)
        group_boxes_by_container.setdefault(str(group.get("container")), []).extend(
            [group_box, compound_group_label_box(group, group_box)]
        )
    group_box_by_id = {
        str(group.get("id")): local_layout_box(group.get("box", []), lane_by_container.get(group.get("container"), 0), layout)
        for group in groups
    }

    container_by_node = {node.get("id"): node.get("container") for node in ir.get("nodes", [])}
    lane_by_node = {node_id: lane_by_container.get(container_id, 0) for node_id, container_id in container_by_node.items()}
    visible_edges = [
        edge for edge in ir.get("edges", [])
        if (edge.get("source"), edge.get("target")) not in hidden_edges
        and edge.get("source") in pos
        and edge.get("target") in pos
    ]
    visible_edges = merge_cross_module_edges(visible_edges, container_by_node, ir)
    visible_edges = merge_bidirectional_edges(visible_edges, ir)
    port_allocator = build_port_allocator(visible_edges, pos, container_by_node)
    internal_channel_allocator = build_internal_channel_allocator(visible_edges, pos, container_by_node, node_group)
    cross_channel_allocator = build_cross_channel_allocator(visible_edges, container_by_node, lane_by_node)
    obstacle_boxes_by_container = compound_obstacle_boxes_by_container(ir, pos, group_boxes_by_container)
    occupied_segments_by_container: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] = {}
    for edge in visible_edges:
        source = edge.get("source")
        target = edge.get("target")
        same_container = container_by_node.get(source) == container_by_node.get(target)
        if same_container:
            container_id = str(container_by_node.get(source))
            edge_svg = draw_compound_internal_edge(
                pos[source],
                pos[target],
                edge,
                node_group.get(source),
                node_group.get(target),
                group_box_by_id,
                port_allocator,
                internal_channel_allocator,
                obstacle_boxes_by_container.get(container_id, []),
                occupied_segments_by_container.get(container_id, []),
                True,
            )
            parts.append(edge_svg)
            occupied_segments_by_container.setdefault(container_id, []).extend(polyline_segments_from_svg(edge_svg))
        else:
            parts.append(draw_compound_cross_edge(
                pos[source],
                pos[target],
                edge,
                lane_by_node.get(source, 0),
                lane_by_node.get(target, 0),
                layout,
                port_allocator,
                cross_channel_allocator,
                occupied_segments_by_container.get(str(container_by_node.get(source)), []),
            ))

    for node_id, node in nodes.items():
        if node_id not in pos or node.get("container") == "bus_kafka":
            continue
        if node.get("kind") == "bus":
            continue
        parts.append(draw_node(node, pos[node_id], container_styles.get(str(node.get("container")))))

    for group in groups:
        lane_index = lane_by_container.get(group.get("container"), 0)
        box = local_layout_box(group.get("box", []), lane_index, layout)
        parts.append(draw_compound_group_label(group, box))

    parts.append(draw_bus(ir, pos))
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def compound_positions(
    ir: dict,
    layout: dict[str, float],
    lane_by_container: dict[str, int],
) -> dict[str, tuple[float, float, float, float]]:
    configured = ir.get("layout", {}).get("nodes", {})
    result: dict[str, tuple[float, float, float, float]] = {}
    for node in ir.get("nodes", []):
        node_id = str(node.get("id"))
        if node_id in configured:
            result[node_id] = local_layout_box(configured[node_id], lane_by_container.get(node.get("container"), 0), layout)
    for node in ir.get("nodes", []):
        if node.get("kind") == "bus":
            result[node.get("id")] = (MARGIN + 150, BUS_Y + 13, WIDTH - MARGIN * 2 - 300, 34)
    return result


def enforce_group_label_clearance(
    pos: dict[str, tuple[float, float, float, float]],
    groups: list[dict],
    lane_by_container: dict[str, int],
    layout: dict[str, float],
) -> None:
    for group in groups:
        group_box = local_layout_box(group.get("box", []), lane_by_container.get(group.get("container"), 0), layout)
        label_box = compound_group_label_box(group, group_box)
        if label_box[2] <= 0 or label_box[3] <= 0:
            continue
        safe_bottom = label_box[1] + label_box[3] + 8
        child_ids = [node_id for node_id in group.get("nodes", []) if node_id in pos]
        for node_id in child_ids:
            x, y, w, h = pos[node_id]
            if y < safe_bottom and horizontal_overlap((x, y, w, h), label_box):
                pos[node_id] = (x, safe_bottom, w, h)
        resolve_group_child_overlaps(pos, child_ids, group_box, gap=10)


def resolve_group_child_overlaps(
    pos: dict[str, tuple[float, float, float, float]],
    child_ids: list[str],
    group_box: tuple[float, float, float, float],
    gap: float,
) -> None:
    ordered = sorted(child_ids, key=lambda node_id: (pos[node_id][1], pos[node_id][0]))
    placed: list[tuple[str, tuple[float, float, float, float]]] = []
    for node_id in ordered:
        x, y, w, h = pos[node_id]
        for _other_id, other in placed:
            if boxes_overlap((x, y, w, h), other, gap):
                y = other[1] + other[3] + gap
        max_y = group_box[1] + group_box[3] - h - 8
        pos[node_id] = (x, min(y, max_y), w, h)
        placed.append((node_id, pos[node_id]))


def horizontal_overlap(
    a: tuple[float, float, float, float],
    b: tuple[float, float, float, float],
) -> bool:
    return not (a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0])


def local_layout_box(raw: list[float], lane_index: int, layout: dict[str, float]) -> tuple[float, float, float, float]:
    x, y, w, h = [float(value) for value in raw[:4]]
    return (lane_x(lane_index, layout) + x, LANE_Y + y, w, h)


def draw_compound_group(group: dict, box: tuple[float, float, float, float], with_label: bool = True) -> str:
    x, y, w, h = box
    color = str(group.get("color") or "#168038")
    fill = str(group.get("fill") or "#F2FFF2")
    dash = ' stroke-dasharray="6 5"' if group.get("dashed") else ""
    label_svg = draw_compound_group_label(group, box) if with_label else ""
    return f'<g><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{fill}" fill-opacity="0.74" stroke="{color}" stroke-width="1.5"{dash}/>{label_svg}</g>'


def draw_compound_group_label(group: dict, box: tuple[float, float, float, float]) -> str:
    x, y, label_w, label_h = compound_group_label_box(group, box)
    color = str(group.get("color") or "#168038")
    fill = str(group.get("fill") or "#F2FFF2")
    label = str(group.get("label") or "")
    if not label:
        return ""
    return (
        f'<g><rect x="{x}" y="{y}" width="{label_w}" height="{label_h}" rx="4" fill="{fill}" fill-opacity="0.98"/>'
        f'<text x="{x + 6}" y="{y + 16}" text-anchor="start" font-size="13" font-family="PingFang SC, Microsoft YaHei, sans-serif" font-weight="700" fill="{color}">{esc(label)}</text></g>'
    )


def compound_group_label_box(group: dict, box: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    x, y, _w, _h = box
    label = str(group.get("label") or "")
    if not label:
        return (x, y, 0, 0)
    return (x + 10, y + 9, max(72, len(label) * 12 + 14), 22)


def compound_obstacle_boxes_by_container(
    ir: dict,
    pos: dict[str, tuple[float, float, float, float]],
    group_boxes_by_container: dict[str, list[tuple[float, float, float, float]]],
) -> dict[str, list[tuple[float, float, float, float]]]:
    result: dict[str, list[tuple[float, float, float, float]]] = {}
    for node in ir.get("nodes", []):
        node_id = node.get("id")
        box = pos.get(node_id)
        if not box or box[2] > 420 or box[3] > 130:
            continue
        result.setdefault(str(node.get("container")), []).append(box)
    for container_id, boxes in group_boxes_by_container.items():
        result.setdefault(container_id, []).extend(boxes)
    return result


def build_port_allocator(
    edges: list[dict],
    pos: dict[str, tuple[float, float, float, float]],
    container_by_node: dict[str, str],
) -> dict[tuple[str, str, str, str, str], tuple[int, int, float]]:
    buckets: dict[tuple[str, str], list[tuple[float, str, str, str]]] = {}
    for edge in edges:
        source = str(edge.get("source"))
        target = str(edge.get("target"))
        if source not in pos or target not in pos:
            continue
        source_side, target_side = preferred_sides(pos[source], pos[target])
        shared_axis = center_first_axis(pos[source], pos[target], source_side, target_side)
        source_axis = shared_axis if shared_axis is not None else port_sort_axis(pos[target], source_side)
        target_axis = shared_axis if shared_axis is not None else port_sort_axis(pos[source], target_side)
        buckets.setdefault((source, source_side), []).append((source_axis, "out", source, target))
        buckets.setdefault((target, target_side), []).append((target_axis, "in", source, target))

    result: dict[tuple[str, str, str, str, str], tuple[int, int, float]] = {}
    for key, items in buckets.items():
        ordered = sorted(items, key=lambda item: (item[0], item[1], item[2], item[3]))
        count = len(ordered)
        for index, (axis, direction, source, target) in enumerate(ordered):
            result[(key[0], key[1], direction, source, target)] = (index, count, axis)
    return result


def build_cross_channel_allocator(
    edges: list[dict],
    container_by_node: dict[str, str],
    lane_by_node: dict[str, int],
) -> dict[tuple[str, str], tuple[int, int]]:
    buckets: dict[tuple[int, int], list[tuple[str, str]]] = {}
    for edge in edges:
        source = str(edge.get("source"))
        target = str(edge.get("target"))
        if container_by_node.get(source) == container_by_node.get(target):
            continue
        source_lane = lane_by_node.get(source, 0)
        target_lane = lane_by_node.get(target, 0)
        if source_lane == target_lane:
            continue
        key = (min(source_lane, target_lane), max(source_lane, target_lane))
        buckets.setdefault(key, []).append((source, target))

    result: dict[tuple[str, str], tuple[int, int]] = {}
    for items in buckets.values():
        ordered = sorted(set(items), key=lambda item: (item[0], item[1]))
        count = len(ordered)
        for index, item in enumerate(ordered):
            result[item] = (index, count)
    return result


def build_internal_channel_allocator(
    edges: list[dict],
    pos: dict[str, tuple[float, float, float, float]],
    container_by_node: dict[str, str],
    node_group: dict[str, str | None],
) -> dict[tuple[str, str], float]:
    buckets: dict[tuple[str | None, str | None, str], list[tuple[float, str, str]]] = {}
    for edge in edges:
        source = str(edge.get("source"))
        target = str(edge.get("target"))
        if source not in pos or target not in pos:
            continue
        container_id = container_by_node.get(source)
        if container_id != container_by_node.get(target):
            continue
        source_side, target_side = preferred_sides(pos[source], pos[target])
        axis = "v" if source_side in {"top", "bottom"} and target_side in {"top", "bottom"} else "h"
        group_id = node_group.get(source) if node_group.get(source) == node_group.get(target) else None
        route_axis = internal_channel_cluster_axis(pos[source], pos[target], axis)
        buckets.setdefault((container_id, group_id, axis), []).append((route_axis, source, target))

    result: dict[tuple[str, str], float] = {}
    for items in buckets.values():
        ordered = sorted(items, key=lambda item: (item[0], item[1], item[2]))
        clustered: list[list[tuple[float, str, str]]] = []
        for item in ordered:
            if not clustered or abs(clustered[-1][-1][0] - item[0]) > 34:
                clustered.append([item])
            else:
                clustered[-1].append(item)
        for cluster in clustered:
            count = len(cluster)
            if count < 2:
                continue
            for index, (_axis, source, target) in enumerate(cluster):
                result[(source, target)] = (index - (count - 1) / 2) * 12
    return result


def route_center_axis(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    axis: str,
) -> float:
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    if axis == "v":
        return (sx + sw / 2 + tx + tw / 2) / 2
    return (sy + sh / 2 + ty + th / 2) / 2


def internal_channel_cluster_axis(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    axis: str,
) -> float:
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    if axis == "v":
        if ty >= sy + sh:
            return (sy + sh + ty) / 2
        if sy >= ty + th:
            return (ty + th + sy) / 2
        return (sy + sh / 2 + ty + th / 2) / 2
    if tx >= sx + sw:
        return (sx + sw + tx) / 2
    if sx >= tx + tw:
        return (tx + tw + sx) / 2
    return (sx + sw / 2 + tx + tw / 2) / 2


def merge_cross_module_edges(edges: list[dict], container_by_node: dict[str, str], ir: dict) -> list[dict]:
    if is_sequence_like_diagram(ir):
        return edges
    merged: list[dict] = []
    seen: dict[tuple[str | None, str | None, str | None], int] = {}
    for edge in edges:
        source = edge.get("source")
        target = edge.get("target")
        source_container = container_by_node.get(source)
        target_container = container_by_node.get(target)
        kind = edge.get("kind")
        if source_container != target_container and kind in {"cross_container", "feedback"}:
            if kind == "cross_container":
                ordered_pair = tuple(sorted((str(source_container), str(target_container))))
                key = (ordered_pair[0], ordered_pair[1], kind)
            else:
                key = (source_container, target_container, kind)
            existing_pos = seen.get(key)
            if existing_pos is not None:
                existing = merged[existing_pos]
                if container_by_node.get(existing.get("source")) != source_container:
                    existing = dict(existing)
                    existing["bidirectional"] = True
                    existing["label"] = ""
                    merged[existing_pos] = existing
                continue
            seen[key] = len(merged)
            merged.append(without_edge_label(edge))
            continue
        merged.append(edge)
    return merged


def merge_bidirectional_edges(edges: list[dict], ir: dict) -> list[dict]:
    """Normalize extracted relations to one drawable edge per node pair.

    Extraction may produce several relations between the same two boxes (same
    direction, reverse direction, or different semantic kinds). Visually, a
    pair of boxes should have one relationship; reverse pairs become one
    bidirectional edge instead of two competing polylines.
    """
    pair_index: dict[tuple[str, str], int] = {}
    merged: list[dict] = []
    for edge in edges:
        edge = normalize_relation_edge(mark_semantic_bidirectional(edge))
        source = str(edge.get("source"))
        target = str(edge.get("target"))
        if not source or not target:
            continue
        pair_key = tuple(sorted((source, target)))
        existing_pos = pair_index.get(pair_key)
        if existing_pos is None:
            pair_index[pair_key] = len(merged)
            merged.append(edge)
            continue
        existing = merged[existing_pos]
        merged[existing_pos] = merge_node_pair_edge(existing, edge)
    return merged


def normalize_relation_edge(edge: dict) -> dict:
    normalized = dict(edge)
    # Control/action nodes already carry their role through node styling. Keeping
    # control edges orange creates a second visual grammar and makes dense flow
    # modules look like they have extra relationships.
    if normalized.get("kind") == "control":
        normalized["kind"] = "flow"
    return normalized


def merge_node_pair_edge(existing: dict, incoming: dict) -> dict:
    merged = dict(existing)
    same_direction = existing.get("source") == incoming.get("source") and existing.get("target") == incoming.get("target")
    if not same_direction or existing.get("bidirectional") or incoming.get("bidirectional"):
        merged["bidirectional"] = True
    merged["kind"] = merged_relation_kind(str(existing.get("kind", "flow")), str(incoming.get("kind", "flow")))
    # Labels are often the reason duplicate-looking edges become cluttered; the
    # normalized edge keeps structure and direction, not competing captions.
    if not same_direction:
        merged["label"] = ""
    return merged


def merged_relation_kind(kind_a: str, kind_b: str) -> str:
    priority = {
        "feedback": 5,
        "cross_container": 4,
        "data": 3,
        "loop": 2,
        "flow": 1,
        "control": 1,
    }
    return kind_a if priority.get(kind_a, 1) >= priority.get(kind_b, 1) else kind_b


def mark_semantic_bidirectional(edge: dict) -> dict:
    if edge.get("bidirectional"):
        return edge
    text_value = f"{edge.get('label', '')} {edge.get('evidence', '')}"
    cooperative = any(keyword in text_value for keyword in ["协作", "交互", "双向", "互联", "互通", "同步"])
    directional = any(keyword in text_value for keyword in ["返回", "反馈", "输出", "发送", "下发", "写入", "输入"])
    if cooperative and not directional:
        marked = dict(edge)
        marked["bidirectional"] = True
        return marked
    return edge


def cross_channel_x(
    source_lane: int,
    target_lane: int,
    layout: dict[str, float],
    edge: dict,
    allocator: dict[tuple[str, str], tuple[int, int]] | None,
) -> float | None:
    if abs(source_lane - target_lane) != 1:
        return None
    left_lane = min(source_lane, target_lane)
    left_edge = lane_x(left_lane, layout) + layout["lane_w"]
    right_edge = lane_x(left_lane + 1, layout)
    center = (left_edge + right_edge) / 2
    if not allocator:
        return center
    index, count = allocator.get((str(edge.get("source")), str(edge.get("target"))), (0, 1))
    if count <= 1:
        return center
    gap = max(1, right_edge - left_edge)
    spacing = min(8, gap / max(2, count))
    offset = (index - (count - 1) / 2) * spacing
    return min(max(center + offset, left_edge + 8), right_edge - 8)


def cross_lane_port_offset(edge: dict, allocator: dict[tuple[str, str], tuple[int, int]] | None) -> float:
    if not allocator:
        return 0.0
    index, count = allocator.get((str(edge.get("source")), str(edge.get("target"))), (0, 1))
    if count <= 1:
        return 0.0
    return (index - (count - 1) / 2) * 10


def clamp(value: float, lower: float, upper: float) -> float:
    if lower > upper:
        return (lower + upper) / 2
    return min(max(value, lower), upper)


def lane_gap_center(left_lane: int, layout: dict[str, float]) -> float:
    left_edge = lane_x(left_lane, layout) + layout["lane_w"]
    right_edge = lane_x(left_lane + 1, layout)
    return (left_edge + right_edge) / 2


def cross_boundary_x(lane: int, direction: int, layout: dict[str, float]) -> float:
    if direction > 0:
        if lane < int(layout["lane_count"]) - 1:
            return lane_gap_center(lane, layout)
        return lane_x(lane, layout) + layout["lane_w"] + layout["lane_gap"] / 2
    if lane > 0:
        return lane_gap_center(lane - 1, layout)
    return lane_x(lane, layout) - layout["lane_gap"] / 2


def shared_straight_axis(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    source_side: str,
    target_side: str,
) -> float | None:
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    if source_side in {"top", "bottom"} and target_side in {"top", "bottom"}:
        overlap_start = max(sx, tx)
        overlap_end = min(sx + sw, tx + tw)
        if overlap_start <= overlap_end:
            preferred = (sx + sw / 2 + tx + tw / 2) / 2
            return min(max(preferred, overlap_start + 10), overlap_end - 10)
    if source_side in {"left", "right"} and target_side in {"left", "right"}:
        overlap_start = max(sy, ty)
        overlap_end = min(sy + sh, ty + th)
        if overlap_start <= overlap_end:
            preferred = (sy + sh / 2 + ty + th / 2) / 2
            return min(max(preferred, overlap_start + 8), overlap_end - 8)
    return None


def preferred_sides(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
) -> tuple[str, str]:
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    source_cx, source_cy = sx + sw / 2, sy + sh / 2
    target_cx, target_cy = tx + tw / 2, ty + th / 2
    dx = target_cx - source_cx
    dy = target_cy - source_cy
    vertical_overlap = min(sy + sh, ty + th) - max(sy, ty)
    horizontal_overlap = min(sx + sw, tx + tw) - max(sx, tx)
    if vertical_overlap <= 4 and abs(dy) >= min(sh, th) * 0.72:
        if dy >= 0:
            return "bottom", "top"
        return "top", "bottom"
    if horizontal_overlap <= 4 and abs(dx) < abs(dy) * 0.82:
        if dy >= 0:
            return "bottom", "top"
        return "top", "bottom"
    if abs(dy) >= abs(dx) * 0.72:
        if dy >= 0:
            return "bottom", "top"
        return "top", "bottom"
    if dx >= 0:
        return "right", "left"
    return "left", "right"


def port_sort_axis(box: tuple[float, float, float, float], side: str) -> float:
    x, y, w, h = box
    return x + w / 2 if side in {"top", "bottom"} else y + h / 2


def allocated_port(
    node_id: str,
    box: tuple[float, float, float, float],
    side: str,
    direction: str,
    source: str,
    target: str,
    allocator: dict[tuple[str, str, str, str, str], tuple[int, int, float]],
) -> tuple[float, float]:
    index, count, axis = allocator.get((node_id, side, direction, source, target), (0, 1, 0.0))
    x, y, w, h = box
    if side == "top":
        return projected_axis_port(axis, x, w, index, count), y
    if side == "bottom":
        return projected_axis_port(axis, x, w, index, count), y + h
    if side == "left":
        return x, projected_axis_port(axis, y, h, index, count)
    return x + w, projected_axis_port(axis, y, h, index, count)


def plan_edge_ports(
    source: str,
    target: str,
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    port_allocator: dict[tuple[str, str, str, str, str], tuple[int, int, float]],
) -> tuple[str, str, tuple[float, float], tuple[float, float]]:
    preferred_source_side, preferred_target_side = preferred_sides(source_box, target_box)
    best: tuple[float, str, str, tuple[float, float], tuple[float, float]] | None = None
    for source_side, target_side in candidate_side_pairs(preferred_source_side, preferred_target_side):
        source_count = port_bucket_count(source, source_side, "out", source, target, port_allocator)
        target_count = port_bucket_count(target, target_side, "in", source, target, port_allocator)
        source_allocated = allocated_port(source, source_box, source_side, "out", source, target, port_allocator)
        target_allocated = allocated_port(target, target_box, target_side, "in", source, target, port_allocator)
        axis = center_first_axis(source_box, target_box, source_side, target_side)
        for source_port, source_bias in candidate_ports_for_side(source_box, source_side, source_allocated, axis, source_count):
            for target_port, target_bias in candidate_ports_for_side(target_box, target_side, target_allocated, axis, target_count):
                points = route_orthogonal_point_list(source_port, target_port, source_side, target_side, source_box, target_box, [])
                cost = route_cost(points, source_box, target_box, [])
                cost += source_bias + target_bias
                if (source_side, target_side) != (preferred_source_side, preferred_target_side):
                    cost += 90
                if side_axis(source_side) != side_axis(preferred_source_side):
                    cost += 45
                if points_are_axis_aligned(source_port[0], source_port[1], target_port[0], target_port[1]):
                    cost -= 35
                if best is None or cost < best[0]:
                    best = (cost, source_side, target_side, source_port, target_port)
    assert best is not None
    return best[1], best[2], best[3], best[4]


def plan_edge_ports_constrained(
    source: str,
    target: str,
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    port_allocator: dict[tuple[str, str, str, str, str], tuple[int, int, float]],
    obstacles: list[tuple[float, float, float, float]],
    occupied_segments: list[tuple[tuple[float, float], tuple[float, float]]] | None = None,
) -> tuple[str, str, tuple[float, float], tuple[float, float]]:
    preferred_source_side, preferred_target_side = preferred_sides(source_box, target_box)
    best: tuple[float, str, str, tuple[float, float], tuple[float, float]] | None = None
    for source_side, target_side in candidate_side_pairs(preferred_source_side, preferred_target_side):
        source_count = port_bucket_count(source, source_side, "out", source, target, port_allocator)
        target_count = port_bucket_count(target, target_side, "in", source, target, port_allocator)
        source_allocated = allocated_port(source, source_box, source_side, "out", source, target, port_allocator)
        target_allocated = allocated_port(target, target_box, target_side, "in", source, target, port_allocator)
        axis = center_first_axis(source_box, target_box, source_side, target_side)
        for source_port, source_bias in candidate_ports_for_side(source_box, source_side, source_allocated, axis, source_count):
            for target_port, target_bias in candidate_ports_for_side(target_box, target_side, target_allocated, axis, target_count):
                points = route_orthogonal_point_list(source_port, target_port, source_side, target_side, source_box, target_box, obstacles, 0.0, occupied_segments)
                cost = route_cost(points, source_box, target_box, obstacles, occupied_segments)
                cost += source_bias + target_bias
                if (source_side, target_side) != (preferred_source_side, preferred_target_side):
                    cost += 45
                if points_are_axis_aligned(source_port[0], source_port[1], target_port[0], target_port[1]):
                    cost -= 30
                if best is None or cost < best[0]:
                    best = (cost, source_side, target_side, source_port, target_port)
    assert best is not None
    return best[1], best[2], best[3], best[4]


def candidate_side_pairs(preferred_source_side: str, preferred_target_side: str) -> list[tuple[str, str]]:
    pairs = [
        (preferred_source_side, preferred_target_side),
        ("right", "left"),
        ("left", "right"),
        ("bottom", "top"),
        ("top", "bottom"),
    ]
    for source_side in ["right", "bottom", "left", "top"]:
        for target_side in ["left", "top", "right", "bottom"]:
            pairs.append((source_side, target_side))
    result: list[tuple[str, str]] = []
    for pair in pairs:
        if pair not in result:
            result.append(pair)
    return result


def side_axis(side: str) -> str:
    return "x" if side in {"top", "bottom"} else "y"


def candidate_ports_for_side(
    box: tuple[float, float, float, float],
    side: str,
    allocated: tuple[float, float],
    axis: float | None,
    bucket_count: int,
) -> list[tuple[tuple[float, float], float]]:
    x, y, w, h = box
    center = side_center_port(box, side)
    if side in {"top", "bottom"}:
        side_y = y if side == "top" else y + h
        raw = [
            (center, 0 if bucket_count <= 1 else 14),
            (allocated, 0 if bucket_count > 1 else 18),
            ((x + w * 0.25, side_y), 34),
            ((x + w * 0.75, side_y), 34),
        ]
        if axis is not None:
            raw.insert(1, ((min(max(axis, x + 14), x + w - 14), side_y), 6))
    else:
        side_x = x if side == "left" else x + w
        raw = [
            (center, 0 if bucket_count <= 1 else 14),
            (allocated, 0 if bucket_count > 1 else 18),
            ((side_x, y + h * 0.25), 34),
            ((side_x, y + h * 0.75), 34),
        ]
        if axis is not None:
            raw.insert(1, ((side_x, min(max(axis, y + 10), y + h - 10)), 6))
    result: list[tuple[tuple[float, float], float]] = []
    for point, bias in raw:
        if all(distance(point, existing) > 3 for existing, _ in result):
            result.append((point, bias))
    return result


def distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def port_bucket_count(
    node_id: str,
    side: str,
    direction: str,
    source: str,
    target: str,
    allocator: dict[tuple[str, str, str, str, str], tuple[int, int, float]],
) -> int:
    return allocator.get((node_id, side, direction, source, target), (0, 1, 0.0))[1]


def center_first_axis(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    source_side: str,
    target_side: str,
) -> float | None:
    if source_side in {"top", "bottom"} and target_side in {"top", "bottom"}:
        return center_projection_axis(source_box, target_box, "x") or shared_straight_axis(source_box, target_box, source_side, target_side)
    if source_side in {"left", "right"} and target_side in {"left", "right"}:
        return center_projection_axis(source_box, target_box, "y") or shared_straight_axis(source_box, target_box, source_side, target_side)
    return None


def projected_axis_port(axis: float, start: float, size: float, index: int, count: int) -> float:
    pad = min(18, size * 0.16)
    lower = start + pad
    upper = start + size - pad
    if count <= 1:
        return min(max(axis, lower), upper) if axis else start + size / 2
    usable = max(1, upper - lower)
    feasible_gap = usable / max(1, count - 1)
    min_gap = min(18, max(10, feasible_gap))
    projected = min(max(axis, lower), upper)
    even = start + size * ((index + 1) / (count + 1))
    # Projection keeps naturally aligned arrows straight. The even fallback keeps
    # dense same-side ports from collapsing into a single arrowhead.
    candidate = projected if abs(projected - even) <= size * 0.42 else even
    min_allowed = lower + index * min_gap
    max_allowed = upper - (count - index - 1) * min_gap
    return min(max(candidate, min_allowed), max_allowed)


def route_orthogonal_points(
    start: tuple[float, float],
    end: tuple[float, float],
    source_side: str,
    target_side: str,
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    obstacles: list[tuple[float, float, float, float]],
    channel_offset: float = 0.0,
    occupied_segments: list[tuple[tuple[float, float], tuple[float, float]]] | None = None,
) -> str:
    return points_to_svg(route_orthogonal_point_list(start, end, source_side, target_side, source_box, target_box, obstacles, channel_offset, occupied_segments))


def route_orthogonal_point_list(
    start: tuple[float, float],
    end: tuple[float, float],
    source_side: str,
    target_side: str,
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    obstacles: list[tuple[float, float, float, float]],
    channel_offset: float = 0.0,
    occupied_segments: list[tuple[tuple[float, float], tuple[float, float]]] | None = None,
) -> list[tuple[float, float]]:
    x1, y1 = start
    x2, y2 = end
    candidates: list[list[tuple[float, float]]] = []
    if points_are_axis_aligned(x1, y1, x2, y2):
        candidates.append([(x1, y1), (x2, y2)])

    if source_side in {"left", "right"} and target_side in {"left", "right"}:
        mid_x = (x1 + x2) / 2
        near_source = x1 + (12 if source_side == "right" else -12)
        near_target = x2 + (12 if target_side == "right" else -12)
        for channel_x in unique_numbers([mid_x + channel_offset, near_source + channel_offset, near_target + channel_offset, clear_between_channel_x(mid_x + channel_offset, x1, x2, y1, y2, obstacles)]):
            candidates.append([(x1, y1), (channel_x, y1), (channel_x, y2), (x2, y2)])
        if horizontal_corridor_blocked(x1, y1, x2, y2, source_box, target_box, obstacles):
            top_y = min(source_box[1], target_box[1]) - 16
            bottom_y = max(source_box[1] + source_box[3], target_box[1] + target_box[3]) + 16
            for channel_y in unique_numbers([top_y, bottom_y]):
                candidates.append([(x1, y1), (x1, channel_y), (x2, channel_y), (x2, y2)])
    elif source_side in {"top", "bottom"} and target_side in {"top", "bottom"}:
        mid_y = (y1 + y2) / 2
        near_source = y1 + (12 if source_side == "bottom" else -12)
        near_target = y2 + (12 if target_side == "bottom" else -12)
        side_y1, side_y2 = y1, y2
        left_channel = clear_channel_x(min(x1, x2) - 20, "left", side_y1, side_y2, obstacles)
        right_channel = clear_channel_x(max(x1, x2) + 20, "right", side_y1, side_y2, obstacles)
        corridor_blocked = vertical_corridor_blocked(x1, y1, x2, y2, source_box, target_box, obstacles)
        shared_axis = clear_vertical_overlap_axis(source_box, target_box, y1, y2, obstacles)
        if shared_axis is not None:
            candidates.append([(x1, y1), (shared_axis, y1), (shared_axis, y2), (x2, y2)])
            if abs(channel_offset) < 0.5 and abs(x1 - x2) < 1:
                candidates.append([(x1, y1), (x2, y2)])
        channel_candidates = [
            mid_y + channel_offset,
            near_source + channel_offset,
            near_target + channel_offset,
            mid_y + channel_offset - 20,
            mid_y + channel_offset + 20,
            near_source + channel_offset - 20,
            near_source + channel_offset + 20,
            near_target + channel_offset - 20,
            near_target + channel_offset + 20,
        ]
        if abs(channel_offset) < 0.5:
            channel_candidates.extend([mid_y, near_source, near_target])
        for channel_y in unique_numbers(channel_candidates):
            candidates.append([(x1, y1), (x1, channel_y), (x2, channel_y), (x2, y2)])
        if corridor_blocked:
            for channel_x in unique_numbers([left_channel, right_channel]):
                y_stub1 = y1 + (16 if source_side == "bottom" else -16)
                y_stub2 = y2 + (-16 if target_side == "top" else 16)
                candidates.append([(x1, y1), (x1, y_stub1), (channel_x, y_stub1), (channel_x, y_stub2), (x2, y_stub2), (x2, y2)])
    else:
        candidates.append([(x1, y1), (x1, y2), (x2, y2)])
        candidates.append([(x1, y1), (x2, y1), (x2, y2)])

    best = min(
        (simplify_points(candidate) for candidate in candidates if len(candidate) >= 2),
        key=lambda item: route_cost(item, source_box, target_box, obstacles, occupied_segments),
    )
    return best


def unique_numbers(values: list[float | None]) -> list[float]:
    result: list[float] = []
    for value in values:
        if value is None:
            continue
        if all(abs(value - existing) > 1 for existing in result):
            result.append(value)
    return result


def simplify_points(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    cleaned: list[tuple[float, float]] = []
    for point in points:
        if cleaned and abs(cleaned[-1][0] - point[0]) < 0.5 and abs(cleaned[-1][1] - point[1]) < 0.5:
            continue
        cleaned.append(point)
    index = 1
    while index < len(cleaned) - 1:
        prev = cleaned[index - 1]
        cur = cleaned[index]
        nxt = cleaned[index + 1]
        if (abs(prev[0] - cur[0]) < 0.5 and abs(cur[0] - nxt[0]) < 0.5) or (
            abs(prev[1] - cur[1]) < 0.5 and abs(cur[1] - nxt[1]) < 0.5
        ):
            cleaned.pop(index)
        else:
            index += 1
    return cleaned


def points_to_svg(points: list[tuple[float, float]]) -> str:
    return " ".join(f"{x},{y}" for x, y in points)


def route_cost(
    points: list[tuple[float, float]],
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    obstacles: list[tuple[float, float, float, float]],
    occupied_segments: list[tuple[tuple[float, float], tuple[float, float]]] | None = None,
) -> float:
    cost = 0.0
    bends = max(0, len(points) - 2)
    cost += bends * 26
    for start, end in zip(points, points[1:]):
        cost += abs(end[0] - start[0]) + abs(end[1] - start[1])
        cost += segment_obstacle_penalty(start, end, source_box, target_box, obstacles)
        cost += segment_occupancy_penalty(start, end, occupied_segments or [])
    return cost


def segment_occupancy_penalty(
    start: tuple[float, float],
    end: tuple[float, float],
    occupied_segments: list[tuple[tuple[float, float], tuple[float, float]]],
) -> float:
    penalty = 0.0
    for other_start, other_end in occupied_segments:
        penalty += parallel_segment_penalty(start, end, other_start, other_end)
    return penalty


def parallel_segment_penalty(
    a1: tuple[float, float],
    a2: tuple[float, float],
    b1: tuple[float, float],
    b2: tuple[float, float],
) -> float:
    ax1, ay1 = a1
    ax2, ay2 = a2
    bx1, by1 = b1
    bx2, by2 = b2
    a_vertical = abs(ax1 - ax2) < 0.5
    b_vertical = abs(bx1 - bx2) < 0.5
    a_horizontal = abs(ay1 - ay2) < 0.5
    b_horizontal = abs(by1 - by2) < 0.5
    if a_horizontal and b_horizontal:
        overlap = interval_overlap((ax1, ax2), (bx1, bx2))
        if overlap <= 8:
            return 0.0
        separation = abs(ay1 - by1)
        if separation < 2:
            return 8_000 + overlap * 40
        if separation < 10:
            return (10 - separation) * overlap * 2
    if a_vertical and b_vertical:
        overlap = interval_overlap((ay1, ay2), (by1, by2))
        if overlap <= 8:
            return 0.0
        separation = abs(ax1 - bx1)
        if separation < 2:
            return 8_000 + overlap * 40
        if separation < 10:
            return (10 - separation) * overlap * 2
    if a_horizontal and b_vertical and orthogonal_segments_cross(a1, a2, b1, b2):
        return 2_500
    if a_vertical and b_horizontal and orthogonal_segments_cross(b1, b2, a1, a2):
        return 2_500
    return 0.0


def interval_overlap(a: tuple[float, float], b: tuple[float, float]) -> float:
    a1, a2 = sorted(a)
    b1, b2 = sorted(b)
    return max(0.0, min(a2, b2) - max(a1, b1))


def orthogonal_segments_cross(
    horizontal_start: tuple[float, float],
    horizontal_end: tuple[float, float],
    vertical_start: tuple[float, float],
    vertical_end: tuple[float, float],
) -> bool:
    hx1, hy = horizontal_start
    hx2, _hy2 = horizontal_end
    vx, vy1 = vertical_start
    _vx2, vy2 = vertical_end
    low_x, high_x = sorted((hx1, hx2))
    low_y, high_y = sorted((vy1, vy2))
    if not (low_x + 4 < vx < high_x - 4 and low_y + 4 < hy < high_y - 4):
        return False
    return True


def segment_obstacle_penalty(
    start: tuple[float, float],
    end: tuple[float, float],
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    obstacles: list[tuple[float, float, float, float]],
) -> float:
    penalty = 0.0
    for box in obstacles:
        if box == source_box or box == target_box:
            continue
        if segment_intersects_box(start, end, expand_box(box, 4)):
            penalty += 100_000
        elif segment_intersects_box(start, end, expand_box(box, 12)):
            penalty += 120
    return penalty


def expand_box(box: tuple[float, float, float, float], pad: float) -> tuple[float, float, float, float]:
    x, y, w, h = box
    return (x - pad, y - pad, w + pad * 2, h + pad * 2)


def segment_intersects_box(
    start: tuple[float, float],
    end: tuple[float, float],
    box: tuple[float, float, float, float],
) -> bool:
    x1, y1 = start
    x2, y2 = end
    bx, by, bw, bh = box
    if abs(x1 - x2) < 0.5:
        x = x1
        low_y, high_y = sorted((y1, y2))
        return bx <= x <= bx + bw and low_y <= by + bh and by <= high_y
    if abs(y1 - y2) < 0.5:
        y = y1
        low_x, high_x = sorted((x1, x2))
        return by <= y <= by + bh and low_x <= bx + bw and bx <= high_x
    return False


def draw_compound_internal_edge(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    edge: dict,
    source_group: str | None,
    target_group: str | None,
    group_boxes_by_id: dict[str, tuple[float, float, float, float]],
    port_allocator: dict[tuple[str, str, str, str, str], tuple[int, int, float]],
    channel_allocator: dict[tuple[str, str], float],
    obstacle_boxes: list[tuple[float, float, float, float]],
    occupied_segments: list[tuple[tuple[float, float], tuple[float, float]]] | None = None,
    prefer_vertical_dogleg: bool = False,
) -> str:
    solid = solid_internal_edge(without_edge_label(edge))
    source = str(edge.get("source"))
    target = str(edge.get("target"))
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    color, _dash = EDGE_STYLE.get(solid.get("kind", "flow"), EDGE_STYLE["flow"])
    route = edge.get("route", {}) if isinstance(edge.get("route"), dict) else {}
    source_boundary = bool(route.get("source_boundary") or route.get("group_boundary") == "source")
    target_boundary = bool(route.get("target_boundary") or route.get("group_boundary") == "target")
    routing_source_box = group_boxes_by_id.get(str(source_group), source_box) if source_boundary and source_group and source_group != target_group else source_box
    routing_target_box = group_boxes_by_id.get(str(target_group), target_box) if target_boundary and target_group and source_group != target_group else target_box
    if routing_source_box != source_box or routing_target_box != target_box:
        source_side, target_side = preferred_sides(routing_source_box, routing_target_box)
        source_port = side_center_port(routing_source_box, source_side)
        target_port = side_center_port(routing_target_box, target_side)
        axis = center_first_axis(routing_source_box, routing_target_box, source_side, target_side)
        if axis is not None:
            if source_side in {"top", "bottom"} and target_side in {"top", "bottom"}:
                source_port = (axis, source_port[1])
                target_port = (axis, target_port[1])
            elif source_side in {"left", "right"} and target_side in {"left", "right"}:
                source_port = (source_port[0], axis)
                target_port = (target_port[0], axis)
    else:
        source_side, target_side, source_port, target_port = plan_edge_ports(source, target, source_box, target_box, port_allocator)
    x1, y1 = source_port
    x2, y2 = target_port
    effective_obstacles = obstacle_boxes
    if source_group and source_group == target_group:
        effective_obstacles = [box for box in obstacle_boxes if box[3] <= 130]
    if routing_source_box == source_box and routing_target_box == target_box:
        source_side, target_side, source_port, target_port = plan_edge_ports_constrained(
            source,
            target,
            source_box,
            target_box,
            port_allocator,
            effective_obstacles,
            occupied_segments,
        )
        x1, y1 = source_port
        x2, y2 = target_port
    vertical_points = preferred_vertical_center_points(source_box, target_box, effective_obstacles)
    if vertical_points and solid.get("kind") in {"flow", "loop", "control"}:
        points = points_to_svg(vertical_points)
        marker = marker_for_points(color, points)
        start_marker = f' marker-start="url(#{marker})"' if edge.get("bidirectional") else ""
        return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5"{start_marker} marker-end="url(#{marker})"/>'
    vertical_dogleg_points = preferred_vertical_dogleg_points(source_box, target_box, effective_obstacles, occupied_segments) if prefer_vertical_dogleg else None
    if vertical_dogleg_points and solid.get("kind") in {"flow", "loop", "control"}:
        points = points_to_svg(vertical_dogleg_points)
        marker = marker_for_points(color, points)
        start_marker = f' marker-start="url(#{marker})"' if edge.get("bidirectional") else ""
        return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5"{start_marker} marker-end="url(#{marker})"/>'
    if edge.get("bidirectional") and solid.get("kind") in {"flow", "loop", "control"}:
        if ty > sy + sh or sy > ty + th:
            points = points_to_svg(bidirectional_side_route_points(source_box, target_box, effective_obstacles, occupied_segments))
            marker = marker_for_points(color, points)
            return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5" marker-start="url(#{marker})" marker-end="url(#{marker})"/>'
    if same_row_back_edge(source_box, target_box, solid):
        x1, y1 = side_center_port(source_box, "right")
        x2, y2 = side_center_port(target_box, "left")
        low_x = min(sx, tx)
        high_x = max(sx + sw, tx + tw)
        left_channel_x = low_x - 18
        right_channel_x = high_x + 18
        channel_y = back_edge_channel_y(source_box, target_box, effective_obstacles) + channel_allocator.get((source, target), 0.0)
        points = points_to_svg(simplify_points([
            (x1, y1),
            (right_channel_x, y1),
            (right_channel_x, channel_y),
            (left_channel_x, channel_y),
            (left_channel_x, y2),
            (x2, y2),
        ]))
        marker = marker_for_points(color, points)
        start_marker = f' marker-start="url(#{marker})"' if edge.get("bidirectional") else ""
        return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5"{start_marker} marker-end="url(#{marker})"/>'
    points = route_orthogonal_points(
        (x1, y1),
        (x2, y2),
        source_side,
        target_side,
        routing_source_box,
        routing_target_box,
        effective_obstacles,
        channel_allocator.get((source, target), 0.0),
        occupied_segments,
    )
    marker = marker_for_points(color, points)
    start_marker = f' marker-start="url(#{marker})"' if edge.get("bidirectional") else ""
    return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5"{start_marker} marker-end="url(#{marker})"/>'


def build_internal_fanout_groups(
    edges: list[dict],
    pos: dict[str, tuple[float, float, float, float]],
    container_by_node: dict[str, str],
) -> dict[str, list[dict]]:
    buckets: dict[str, list[dict]] = {}
    for edge in edges:
        source = str(edge.get("source"))
        target = str(edge.get("target"))
        if source not in pos or target not in pos:
            continue
        if container_by_node.get(source) != container_by_node.get(target):
            continue
        if edge.get("kind") in {"loop", "feedback"} or edge.get("bidirectional"):
            continue
        sx, sy, sw, sh = pos[source]
        tx, ty, _tw, _th = pos[target]
        if ty <= sy + sh + 8:
            continue
        buckets.setdefault(source, []).append(edge)
    return {
        source: group
        for source, group in buckets.items()
        if len({str(edge.get("target")) for edge in group}) >= 3
        and same_target_row([pos[str(edge.get("target"))] for edge in group if str(edge.get("target")) in pos])
    }


def build_internal_fanin_groups(
    edges: list[dict],
    pos: dict[str, tuple[float, float, float, float]],
    container_by_node: dict[str, str],
) -> dict[str, list[dict]]:
    buckets: dict[str, list[dict]] = {}
    for edge in edges:
        source = str(edge.get("source"))
        target = str(edge.get("target"))
        if source not in pos or target not in pos:
            continue
        if container_by_node.get(source) != container_by_node.get(target):
            continue
        if edge.get("kind") in {"loop", "feedback"} or edge.get("bidirectional"):
            continue
        sx, sy, _sw, sh = pos[source]
        tx, ty, _tw, _th = pos[target]
        if ty <= sy + sh + 8:
            continue
        buckets.setdefault(target, []).append(edge)
    return {
        target: group
        for target, group in buckets.items()
        if len({str(edge.get("source")) for edge in group}) >= 3
        and same_source_row([pos[str(edge.get("source"))] for edge in group if str(edge.get("source")) in pos])
    }


def same_target_row(boxes: list[tuple[float, float, float, float]]) -> bool:
    if len(boxes) < 3:
        return False
    centers = [box[1] + box[3] / 2 for box in boxes]
    return max(centers) - min(centers) <= 18


def same_source_row(boxes: list[tuple[float, float, float, float]]) -> bool:
    if len(boxes) < 3:
        return False
    centers = [box[1] + box[3] / 2 for box in boxes]
    return max(centers) - min(centers) <= 18


def bus_group_edge_keys(groups: dict[str, list[dict]]) -> set[tuple[str, str]]:
    return {
        (str(edge.get("source")), str(edge.get("target")))
        for group in groups.values()
        for edge in group
    }


def draw_internal_fanout_group(
    source: str,
    edges: list[dict],
    pos: dict[str, tuple[float, float, float, float]],
) -> str:
    source_box = pos[source]
    targets = [str(edge.get("target")) for edge in edges if str(edge.get("target")) in pos]
    if not targets:
        return ""
    sx, sy, sw, sh = source_box
    target_boxes = [pos[target] for target in targets]
    source_x = sx + sw / 2
    source_y = sy + sh
    min_target_top = min(box[1] for box in target_boxes)
    bus_y = (source_y + min_target_top) / 2
    color, _dash = EDGE_STYLE["flow"]
    marker = marker_for_color(color)
    min_x = min(source_x, *(box[0] + box[2] / 2 for box in target_boxes))
    max_x = max(source_x, *(box[0] + box[2] / 2 for box in target_boxes))
    parts = [
        f'<polyline points="{source_x},{source_y} {source_x},{bus_y} {min_x},{bus_y} {max_x},{bus_y}" fill="none" stroke="{color}" stroke-width="1.5"/>'
    ]
    for target in sorted(targets, key=lambda item: (pos[item][0], pos[item][1], item)):
        tx, ty, tw, _th = pos[target]
        target_x = tx + tw / 2
        points = f"{target_x},{bus_y} {target_x},{ty}"
        parts.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5" marker-end="url(#{marker})"/>')
    return "".join(parts)


def draw_internal_fanin_group(
    target: str,
    edges: list[dict],
    pos: dict[str, tuple[float, float, float, float]],
) -> str:
    target_box = pos[target]
    sources = [str(edge.get("source")) for edge in edges if str(edge.get("source")) in pos]
    if not sources:
        return ""
    tx, ty, tw, _th = target_box
    source_boxes = [pos[source] for source in sources]
    target_x = tx + tw / 2
    target_y = ty
    max_source_bottom = max(box[1] + box[3] for box in source_boxes)
    bus_y = (max_source_bottom + target_y) / 2
    color, _dash = EDGE_STYLE["flow"]
    marker = marker_for_color(color)
    source_centers = [box[0] + box[2] / 2 for box in source_boxes]
    min_x = min(target_x, *source_centers)
    max_x = max(target_x, *source_centers)
    parts = [
        f'<polyline points="{min_x},{bus_y} {max_x},{bus_y} {target_x},{bus_y} {target_x},{target_y}" fill="none" stroke="{color}" stroke-width="1.5" marker-end="url(#{marker})"/>'
    ]
    for source in sorted(sources, key=lambda item: (pos[item][0], pos[item][1], item)):
        sx, sy, sw, sh = pos[source]
        source_x = sx + sw / 2
        source_y = sy + sh
        parts.append(f'<polyline points="{source_x},{source_y} {source_x},{bus_y}" fill="none" stroke="{color}" stroke-width="1.5"/>')
    return "".join(parts)


def preferred_vertical_center_points(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    obstacles: list[tuple[float, float, float, float]],
) -> list[tuple[float, float]] | None:
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    if ty >= sy + sh + 8:
        y1 = sy + sh
        y2 = ty
    elif sy >= ty + th + 8:
        y1 = sy
        y2 = ty + th
    else:
        return None
    axis = clear_vertical_overlap_axis(source_box, target_box, y1, y2, obstacles)
    if axis is None:
        return None
    return [(axis, y1), (axis, y2)]


def preferred_vertical_dogleg_points(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    obstacles: list[tuple[float, float, float, float]],
    occupied_segments: list[tuple[tuple[float, float], tuple[float, float]]] | None = None,
) -> list[tuple[float, float]] | None:
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    if ty >= sy + sh + 8:
        source_side, target_side = "bottom", "top"
        source_port = (sx + sw / 2, sy + sh)
        target_port = (tx + tw / 2, ty)
    elif sy >= ty + th + 8:
        source_side, target_side = "top", "bottom"
        source_port = (sx + sw / 2, sy)
        target_port = (tx + tw / 2, ty + th)
    else:
        return None
    points = route_orthogonal_point_list(
        source_port,
        target_port,
        source_side,
        target_side,
        source_box,
        target_box,
        obstacles,
        0.0,
        occupied_segments,
    )
    if route_cost(points, source_box, target_box, obstacles, occupied_segments) >= 80_000:
        return None
    if any(segment_occupancy_penalty(start, end, occupied_segments or []) >= 1 for start, end in zip(points, points[1:])):
        return None
    return points


def same_row_back_edge(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    edge: dict,
) -> bool:
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    same_row = abs((sy + sh / 2) - (ty + th / 2)) <= max(sh, th) * 0.35
    source_right_of_target = sx + sw / 2 > tx + tw / 2
    spans_over_space = sx - (tx + tw) > 24
    return same_row and source_right_of_target and spans_over_space and edge.get("kind") in {"flow", "loop", "control"}


def back_edge_channel_y(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    obstacles: list[tuple[float, float, float, float]],
) -> float:
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    row_bottom = max(sy + sh, ty + th)
    low_x = min(sx, tx)
    high_x = max(sx + sw, tx + tw)
    channel_y = row_bottom + 16
    for bx, by, bw, bh in obstacles:
        if (bx, by, bw, bh) in {source_box, target_box}:
            continue
        overlaps_span = low_x <= bx + bw and bx <= high_x
        close_below = row_bottom + 8 <= by <= row_bottom + 120
        if overlaps_span and close_below:
            channel_y = max(channel_y, by + bh + 16)
    return channel_y


def points_are_axis_aligned(x1: float, y1: float, x2: float, y2: float) -> bool:
    return abs(x1 - x2) < 1 or abs(y1 - y2) < 1


def vertical_corridor_blocked(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    obstacles: list[tuple[float, float, float, float]],
) -> bool:
    corridor_x1 = min(x1, x2) - 4
    corridor_x2 = max(x1, x2) + 4
    corridor_y1 = min(y1, y2)
    corridor_y2 = max(y1, y2)
    for box in obstacles:
        if box == source_box or box == target_box:
            continue
        bx, by, bw, bh = box
        source_c = (source_box[0] + source_box[2] / 2, source_box[1] + source_box[3] / 2)
        target_c = (target_box[0] + target_box[2] / 2, target_box[1] + target_box[3] / 2)
        if point_in_box(source_c, box) or point_in_box(target_c, box):
            continue
        if corridor_x1 <= bx + bw and bx <= corridor_x2 and corridor_y1 <= by + bh and by <= corridor_y2:
            return True
    return False


def horizontal_corridor_blocked(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    obstacles: list[tuple[float, float, float, float]],
) -> bool:
    corridor_x1 = min(x1, x2)
    corridor_x2 = max(x1, x2)
    corridor_y1 = min(y1, y2) - 4
    corridor_y2 = max(y1, y2) + 4
    for box in obstacles:
        if box == source_box or box == target_box:
            continue
        bx, by, bw, bh = box
        if corridor_x1 <= bx + bw and bx <= corridor_x2 and corridor_y1 <= by + bh and by <= corridor_y2:
            return True
    return False


def clear_channel_x(
    candidate: float,
    side: str,
    y1: float,
    y2: float,
    obstacles: list[tuple[float, float, float, float]],
) -> float:
    low_y, high_y = sorted((y1, y2))
    channel = candidate
    for box in obstacles:
        bx, by, bw, bh = box
        if high_y < by - 8 or by + bh + 8 < low_y:
            continue
        if side == "left" and channel >= bx - 8:
            channel = bx - 18
        elif side == "right" and channel <= bx + bw + 8:
            channel = bx + bw + 18
    return max(24, min(WIDTH - 24, channel))


def side_channel_x_avoiding_obstacles(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    side: str,
    obstacles: list[tuple[float, float, float, float]],
    pad: float = 18,
) -> float:
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    low_y = min(sy + sh / 2, ty + th / 2)
    high_y = max(sy + sh / 2, ty + th / 2)
    blocking = [
        box
        for box in obstacles
        if box not in {source_box, target_box}
        and not (box[1] + box[3] + 6 < low_y or high_y < box[1] - 6)
    ]
    if side == "right":
        return max([sx + sw, tx + tw, *(box[0] + box[2] for box in blocking)]) + pad
    return min([sx, tx, *(box[0] for box in blocking)]) - pad


def bidirectional_side_route_points(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    obstacles: list[tuple[float, float, float, float]],
    occupied_segments: list[tuple[tuple[float, float], tuple[float, float]]] | None = None,
) -> list[tuple[float, float]]:
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    source_cx, source_cy = sx + sw / 2, sy + sh / 2
    target_cx, target_cy = tx + tw / 2, ty + th / 2
    preferred = "left" if abs(target_cy - source_cy) > abs(target_cx - source_cx) else ("right" if source_cx <= target_cx else "left")
    candidates: list[tuple[float, list[tuple[float, float]]]] = []
    for side in [preferred, "left" if preferred == "right" else "right"]:
        x1, y1 = side_center_port(source_box, side)
        x2, y2 = side_center_port(target_box, side)
        channel_x = side_channel_x_avoiding_obstacles(source_box, target_box, side, obstacles)
        points = simplify_points([(x1, y1), (channel_x, y1), (channel_x, y2), (x2, y2)])
        hard_conflicts = route_hard_conflict_count(points, occupied_segments or [])
        cost = route_cost(points, source_box, target_box, obstacles, occupied_segments)
        if side != preferred:
            cost += 28
        candidates.append((hard_conflicts, cost, points))
    return min(candidates, key=lambda item: (item[0], item[1]))[2]


def route_hard_conflict_count(
    points: list[tuple[float, float]],
    occupied_segments: list[tuple[tuple[float, float], tuple[float, float]]],
) -> int:
    count = 0
    for start, end in zip(points, points[1:]):
        for other_start, other_end in occupied_segments:
            if parallel_segment_penalty(start, end, other_start, other_end) >= 2_000:
                count += 1
    return count


def clear_vertical_overlap_axis(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    y1: float,
    y2: float,
    obstacles: list[tuple[float, float, float, float]],
) -> float | None:
    sx, _sy, sw, _sh = source_box
    tx, _ty, tw, _th = target_box
    left = max(sx + 16, tx + 16)
    right = min(sx + sw - 16, tx + tw - 16)
    if left > right:
        return None
    node_obstacles = [box for box in obstacles if box[3] <= 130]
    candidates = [
        (left + right) / 2,
        right,
        left,
        right - 10,
        left + 10,
    ]
    for x in candidates:
        if left <= x <= right and not vertical_corridor_blocked(x, y1, x, y2, source_box, target_box, node_obstacles):
            return x
    return None


def clear_between_channel_x(
    candidate: float,
    x1: float,
    x2: float,
    y1: float,
    y2: float,
    obstacles: list[tuple[float, float, float, float]],
) -> float:
    if not vertical_line_hits_obstacle(candidate, y1, y2, obstacles):
        return candidate
    lo, hi = sorted((x1, x2))
    candidates = [hi - 8, lo + 8, hi - 12, lo + 12, (lo + hi) / 2]
    for item in candidates:
        if lo <= item <= hi and not vertical_line_hits_obstacle(item, y1, y2, obstacles):
            return item
    return candidate


def vertical_line_hits_obstacle(
    x: float,
    y1: float,
    y2: float,
    obstacles: list[tuple[float, float, float, float]],
) -> bool:
    low_y, high_y = sorted((y1, y2))
    for bx, by, bw, bh in obstacles:
        if bx - 4 <= x <= bx + bw + 4 and low_y <= by + bh + 4 and by - 4 <= high_y:
            return True
    return False


def point_in_box(point: tuple[float, float], box: tuple[float, float, float, float]) -> bool:
    x, y = point
    bx, by, bw, bh = box
    return bx <= x <= bx + bw and by <= y <= by + bh


def cross_centerline_feasible(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    source_lane: int,
    target_lane: int,
    layout: dict[str, float],
) -> bool:
    if source_lane == target_lane:
        return False
    if abs(y1 - y2) > 38:
        return False
    if abs(source_lane - target_lane) == 1:
        gap = lane_gap_center(min(source_lane, target_lane), layout)
        return min(x1, x2) <= gap <= max(x1, x2)
    return True


def center_port_cross_points(x1: float, y1: float, x2: float, y2: float) -> str:
    if abs(y1 - y2) <= 4:
        return f"{x1},{y1} {x2},{y2}"
    mid_x = (x1 + x2) / 2
    return f"{x1},{y1} {mid_x},{y1} {mid_x},{y2} {x2},{y2}"


def draw_compound_cross_edge(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    edge: dict,
    source_lane: int,
    target_lane: int,
    layout: dict[str, float],
    port_allocator: dict[tuple[str, str, str, str, str], tuple[int, int, float]] | None = None,
    cross_channel_allocator: dict[tuple[str, str], tuple[int, int]] | None = None,
    source_occupied_segments: list[tuple[tuple[float, float], tuple[float, float]]] | None = None,
) -> str:
    if edge.get("kind") == "feedback":
        return draw_swimlane_feedback_edge(source_box, target_box, edge, source_lane, target_lane, layout)
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    color, dash = EDGE_STYLE.get(edge.get("kind", "cross_container"), EDGE_STYLE["cross_container"])
    if not dash:
        dash = "6 5"
    dash_attr = f' stroke-dasharray="{dash}"'
    if edge.get("kind") in {"data", "cross_container"} and (ty >= BUS_Y - 4 or sy >= BUS_Y - 4):
        bus_dash_attr = dash_attr or ' stroke-dasharray="6 5"'
        if ty >= BUS_Y - 4:
            channel_x = lane_x(source_lane, layout) + layout["lane_w"] - 18
            source_x = sx + sw / 2
            source_y = sy + sh
            stub_y = min(BUS_Y - 10, source_y + 14)
            points = points_to_svg(simplify_points([
                (source_x, source_y),
                (source_x, stub_y),
                (channel_x, stub_y),
                (channel_x, ty),
            ]))
        else:
            channel_x = lane_x(target_lane, layout) + layout["lane_w"] - 18
            points = points_to_svg(simplify_points([
                (channel_x, sy),
                (channel_x, ty + th / 2),
                (tx + tw, ty + th / 2),
            ]))
        marker = marker_for_points(color, points)
        return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5"{bus_dash_attr} marker-end="url(#{marker})"/>'
    if target_lane >= source_lane:
        source_side, target_side = "right", "left"
        x1, y1 = sx + sw, sy + sh / 2
        x2, y2 = tx, ty + th / 2
        source_boundary = cross_boundary_x(source_lane, 1, layout)
        target_boundary = cross_boundary_x(target_lane, -1, layout)
    else:
        source_side, target_side = "left", "right"
        x1, y1 = sx, sy + sh / 2
        x2, y2 = tx + tw, ty + th / 2
        source_boundary = cross_boundary_x(source_lane, -1, layout)
        target_boundary = cross_boundary_x(target_lane, 1, layout)
    if port_allocator is not None:
        source = str(edge.get("source"))
        target = str(edge.get("target"))
        x1, y1 = allocated_port(source, source_box, source_side, "out", source, target, port_allocator)
        x2, y2 = allocated_port(target, target_box, target_side, "in", source, target, port_allocator)
    lane_offset = cross_lane_port_offset(edge, cross_channel_allocator)
    if abs(lane_offset) > 0.5:
        if source_side in {"left", "right"}:
            y1 = clamp(y1 + lane_offset, sy + 10, sy + sh - 10)
        if target_side in {"left", "right"}:
            y2 = clamp(y2 + lane_offset, ty + 10, ty + th - 10)
    if source_side in {"left", "right"}:
        y1 = side_port_y_avoiding_overlap(source_box, source_side, x1, y1, source_boundary, source_occupied_segments or [])
    center_x1, center_y1 = side_center_port(source_box, source_side)
    center_x2, center_y2 = side_center_port(target_box, target_side)
    if cross_centerline_feasible(center_x1, center_y1, center_x2, center_y2, source_lane, target_lane, layout):
        x1, y1, x2, y2 = center_x1, center_y1, center_x2, center_y2
        points = center_port_cross_points(x1, y1, x2, y2)
    elif abs(y1 - y2) <= 24:
        points = f"{x1},{y1} {x2},{y2}"
    else:
        channel_x = cross_channel_x(source_lane, target_lane, layout, edge, cross_channel_allocator)
        if channel_x is not None:
            source_boundary = target_boundary = channel_x
        points = f"{x1},{y1} {source_boundary},{y1} {source_boundary},{y2} {target_boundary},{y2} {x2},{y2}"
    label = ""
    if edge.get("label") and abs(x2 - x1) > 90:
        label = edge_label_svg(str(edge.get("label")), (x1 + x2) / 2, min(y1, y2) - 8, color)
    marker = marker_for_points(color, points)
    return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5"{dash_attr} marker-end="url(#{marker})"/>{label}'


def side_port_y_avoiding_overlap(
    source_box: tuple[float, float, float, float],
    side: str,
    x1: float,
    y1: float,
    boundary_x: float,
    occupied_segments: list[tuple[tuple[float, float], tuple[float, float]]],
) -> float:
    _sx, sy, _sw, sh = source_box
    candidates = [0, -12, 12, -20, 20, -28, 28]
    for delta in candidates:
        candidate_y = clamp(y1 + delta, sy + 9, sy + sh - 9)
        segment = ((x1, candidate_y), (boundary_x, candidate_y))
        if all(parallel_segment_penalty(segment[0], segment[1], other[0], other[1]) < 1 for other in occupied_segments):
            return candidate_y
    return y1


def svg_header(width: int, height: int, title: str) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        "<defs>",
        '<marker id="arrow-blue" markerWidth="10" markerHeight="10" refX="9" refY="3" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L0,6 L9,3 z" fill="#1F6FEB"/></marker>',
        '<marker id="arrow-blue-small" markerWidth="4.4" markerHeight="4.4" refX="3.9" refY="1.45" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L0,2.9 L3.9,1.45 z" fill="#1F6FEB"/></marker>',
        '<marker id="arrow-green" markerWidth="10" markerHeight="10" refX="9" refY="3" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L0,6 L9,3 z" fill="#168038"/></marker>',
        '<marker id="arrow-green-small" markerWidth="4.4" markerHeight="4.4" refX="3.9" refY="1.45" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L0,2.9 L3.9,1.45 z" fill="#168038"/></marker>',
        '<marker id="arrow-orange" markerWidth="10" markerHeight="10" refX="9" refY="3" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L0,6 L9,3 z" fill="#E08100"/></marker>',
        '<marker id="arrow-orange-small" markerWidth="4.4" markerHeight="4.4" refX="3.9" refY="1.45" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L0,2.9 L3.9,1.45 z" fill="#E08100"/></marker>',
        '<marker id="arrow-purple" markerWidth="10" markerHeight="10" refX="9" refY="3" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L0,6 L9,3 z" fill="#B000B5"/></marker>',
        '<marker id="arrow-purple-small" markerWidth="4.4" markerHeight="4.4" refX="3.9" refY="1.45" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L0,2.9 L3.9,1.45 z" fill="#B000B5"/></marker>',
        '<marker id="arrow-cyan" markerWidth="10" markerHeight="10" refX="9" refY="3" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L0,6 L9,3 z" fill="#0B7285"/></marker>',
        '<marker id="arrow-cyan-small" markerWidth="4.4" markerHeight="4.4" refX="3.9" refY="1.45" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L0,2.9 L3.9,1.45 z" fill="#0B7285"/></marker>',
        '<marker id="arrow-black" markerWidth="10" markerHeight="10" refX="9" refY="3" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L0,6 L9,3 z" fill="#111111"/></marker>',
        '<marker id="arrow-black-small" markerWidth="4.4" markerHeight="4.4" refX="3.9" refY="1.45" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L0,2.9 L3.9,1.45 z" fill="#111111"/></marker>',
        '<marker id="arrow-black-sequence" markerWidth="5.6" markerHeight="5.6" refX="5.0" refY="1.8" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L0,3.6 L5.0,1.8 z" fill="#111111"/></marker>',
        "</defs>",
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="{width / 2}" y="24" text-anchor="middle" font-size="20" font-family="PingFang SC, Microsoft YaHei, sans-serif" font-weight="700">{esc(title)}</text>',
    ]


def render_swimlane_svg(ir: dict, layout_engine: str = "auto") -> str:
    lanes = [c for c in ir.get("containers", []) if c.get("kind") == "swimlane"]
    nodes = {node["id"]: node for node in ir.get("nodes", [])}
    container_styles = module_styles_by_container(ir.get("containers", []))
    layout = build_layout(max(1, len(lanes)))
    pos = build_layered_swimlane_positions(ir, lanes, layout, layout_engine=layout_engine)
    lane_by_node = {node.get("id"): lane_index_by_container(lanes).get(node.get("container"), 0) for node in ir.get("nodes", [])}
    container_by_node = {node.get("id"): node.get("container") for node in ir.get("nodes", [])}
    parts = svg_header(WIDTH, HEIGHT, ir.get("title", "架构流程图"))
    sequence_like = is_sequence_like_diagram(ir)

    for idx, lane in enumerate(lanes):
        x = lane_x(idx, layout)
        style = container_styles.get(str(lane.get("id")), module_style_for_container(lane, idx))
        fill, stroke, title_color = style["section_fill"], style["section_stroke"], style["title_color"]
        lane_w = layout["lane_w"]
        parts.append(f'<rect x="{x}" y="{LANE_Y}" width="{lane_w}" height="{LANE_H}" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="2"/>')
        parts.append(f'<rect x="{x}" y="{LANE_Y}" width="{lane_w}" height="42" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="2"/>')
        parts.append(f'<text x="{x + lane_w / 2}" y="{LANE_Y + 27}" text-anchor="middle" font-size="16" font-family="PingFang SC, Microsoft YaHei, sans-serif" font-weight="700" fill="{title_color}">{esc(lane.get("label", ""))}</text>')

    visible_edges = [edge for edge in ir.get("edges", []) if edge.get("source") in pos and edge.get("target") in pos]
    visible_edges = merge_cross_module_edges(visible_edges, container_by_node, ir)
    visible_edges = merge_bidirectional_edges(visible_edges, ir)
    internal_edges = [edge for edge in visible_edges if container_by_node.get(edge.get("source")) == container_by_node.get(edge.get("target"))]
    cross_edges = [edge for edge in visible_edges if container_by_node.get(edge.get("source")) != container_by_node.get(edge.get("target"))]
    port_allocator = build_port_allocator(visible_edges, pos, container_by_node)
    internal_channel_allocator = build_internal_channel_allocator(visible_edges, pos, container_by_node, {})
    cross_channel_allocator = build_cross_channel_allocator(visible_edges, container_by_node, lane_by_node)
    obstacle_boxes_by_container: dict[str, list[tuple[float, float, float, float]]] = {}
    for node in ir.get("nodes", []):
        node_id = node.get("id")
        if node_id in pos and node.get("container") != "bus_kafka" and node.get("kind") != "bus":
            obstacle_boxes_by_container.setdefault(str(node.get("container")), []).append(pos[node_id])
    occupied_segments_by_container: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] = {}
    fanout_groups = build_internal_fanout_groups(internal_edges, pos, container_by_node)
    fanin_groups = build_internal_fanin_groups(internal_edges, pos, container_by_node)
    bus_edge_keys = bus_group_edge_keys(fanout_groups) | bus_group_edge_keys(fanin_groups)
    for source, group_edges in fanout_groups.items():
        container_id = str(container_by_node.get(source))
        fanout_svg = draw_internal_fanout_group(source, group_edges, pos)
        parts.append(fanout_svg)
        occupied_segments_by_container.setdefault(container_id, []).extend(polyline_segments_from_svg(fanout_svg))
    for target, group_edges in fanin_groups.items():
        container_id = str(container_by_node.get(target))
        fanin_svg = draw_internal_fanin_group(target, group_edges, pos)
        parts.append(fanin_svg)
        occupied_segments_by_container.setdefault(container_id, []).extend(polyline_segments_from_svg(fanin_svg))
    for edge in internal_edges:
        source = edge.get("source")
        target = edge.get("target")
        if source not in pos or target not in pos:
            continue
        if (str(source), str(target)) in bus_edge_keys:
            continue
        container_id = str(container_by_node.get(source))
        edge_svg = draw_compound_internal_edge(
            pos[source],
            pos[target],
            edge,
            None,
            None,
            {},
            port_allocator,
            internal_channel_allocator,
            obstacle_boxes_by_container.get(container_id, []),
            occupied_segments_by_container.get(container_id, []),
            True,
        )
        parts.append(edge_svg)
        occupied_segments_by_container.setdefault(container_id, []).extend(polyline_segments_from_svg(edge_svg))
    for edge in cross_edges:
        source = edge.get("source")
        target = edge.get("target")
        if source not in pos or target not in pos:
            continue
        profiled_edge = readable_cross_label(profiled_cross_edge(edge, ir))
        if sequence_like:
            parts.append(draw_sequence_cross_edge(
                pos[source],
                pos[target],
                profiled_edge,
                lane_by_node.get(source, 0),
                lane_by_node.get(target, 0),
                layout,
            ))
        else:
            parts.append(draw_swimlane_cross_edge(
                pos[source],
                pos[target],
                profiled_edge,
                lane_by_node.get(source, 0),
                lane_by_node.get(target, 0),
                layout,
                port_allocator,
                cross_channel_allocator,
                obstacle_boxes_by_container.get(str(container_by_node.get(source)), []),
                occupied_segments_by_container.get(str(container_by_node.get(source)), []),
            ))

    for node_id, node in nodes.items():
        if node_id not in pos:
            continue
        if node.get("container") == "bus_kafka" or node.get("kind") == "bus":
            continue
        parts.append(draw_node(node, pos[node_id], container_styles.get(str(node.get("container")))))

    parts.append(draw_bus(ir, pos))
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def render_external_interface_svg(ir: dict) -> str:
    width, height = 900, 560
    containers = list(ir.get("containers", []))
    nodes = {node["id"]: node for node in ir.get("nodes", [])}
    nodes_by_container = group_nodes_by_container(ir)
    left = first_external_container(containers, nodes_by_container) or (containers[0] if containers else {"id": "left", "label": "外部环境", "color": "blue"})
    right_candidates = [container for container in containers if container.get("id") != left.get("id")]
    right = right_candidates[0] if right_candidates else {"id": "right", "label": "系统", "color": "green"}
    left_box = (32, 56, 250, 430)
    right_box = (310, 56, 560, 430)
    parts = svg_header(width, height, ir.get("title", "外部接口通信拓扑图"))
    parts.append(draw_plain_panel(left.get("label", "外部环境"), left_box, title_size=26))
    parts.append(draw_plain_panel(right.get("label", "系统"), right_box, title_size=26))

    pos: dict[str, tuple[float, float, float, float]] = {}
    left_nodes = nodes_by_container.get(left.get("id"), [])
    if "外部" not in str(left.get("label", "")):
        left_nodes = [node for node in left_nodes if node.get("kind") == "external"]
    for index, node in enumerate(left_nodes):
        pos[node["id"]] = (70, 175 + index * 100, 170, 54)

    right_nodes = nodes_by_container.get(right.get("id"), [])
    components = [node for node in right_nodes if node.get("kind") == "component"]
    group_nodes = [node for node in right_nodes if node.get("kind") != "component"]
    if group_nodes and components:
        group = group_nodes[0]
        group_box = (440, 170, 360, 250)
        pos[group["id"]] = group_box
        parts.append(draw_plain_group(group.get("label", ""), group_box, title_size=24))
        for index, node in enumerate(components):
            pos[node["id"]] = (505, 235 + index * 95, 230, 58)
    else:
        for index, node in enumerate(right_nodes):
            pos[node["id"]] = (470, 190 + index * 86, 250, 58)

    for edge in ir.get("edges", []):
        if edge.get("source") in pos and edge.get("target") in pos:
            target = nodes.get(edge.get("target"), {})
            source = nodes.get(edge.get("source"), {})
            if node_is_group_background(target, pos[edge["target"]]) and source.get("container") == target.get("container"):
                continue
            parts.append(draw_plain_edge(pos[edge["source"]], pos[edge["target"]], sparse_edge_label(edge, 12)))
    for node in nodes.values():
        node_id = node.get("id")
        if node_id in pos and not node_is_group_background(node, pos[node_id]):
            parts.append(draw_plain_node(node, pos[node_id]))
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def render_internal_interface_svg(ir: dict) -> str:
    width, height = 1180, 760
    containers = list(ir.get("containers", []))
    nodes = {node["id"]: node for node in ir.get("nodes", [])}
    nodes_by_container = group_nodes_by_container(ir)
    parts = svg_header(width, height, ir.get("title", "内部接口通信拓扑图"))
    external = first_external_container(containers, nodes_by_container) or (containers[0] if containers else {"id": "external", "label": "外部环境"})
    system_label = str(ir.get("system_label") or "系统边界")
    external_box = (60, 58, 160, 600)
    system_box = (250, 58, 870, 600)
    system_label = next((container.get("label") for container in containers if container.get("id") != external.get("id")), system_label)
    if not system_label or "外部" in str(system_label):
        system_label = "系统边界"
    external_label = external.get("label", "外部环境") if "外部" in str(external.get("label", "")) else "外部环境"
    parts.append(draw_plain_panel(external_label, external_box, title_size=18))
    parts.append(draw_plain_panel(system_label, system_box, title_size=20))

    pos: dict[str, tuple[float, float, float, float]] = {}
    place_internal_interface_nodes(containers, nodes_by_container, pos, external_box, system_box)

    for edge in ir.get("edges", []):
        if edge.get("source") in pos and edge.get("target") in pos:
            parts.append(draw_plain_edge(pos[edge["source"]], pos[edge["target"]], sparse_edge_label(edge, 0)))
    for node in nodes.values():
        node_id = node.get("id")
        if node_id in pos:
            parts.append(draw_plain_node(node, pos[node_id]))
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def render_dfd_svg(ir: dict) -> str:
    if ir.get("layout_profile") == "docx_dfd":
        return render_docx_dfd_svg(ir)
    width, height = 1320, 720
    containers = [c for c in ir.get("containers", []) if c.get("kind") == "swimlane"]
    external_groups = [c for c in ir.get("containers", []) if c.get("kind") == "external_group"]
    nodes = {node["id"]: node for node in ir.get("nodes", [])}
    nodes_by_container = group_nodes_by_container(ir)
    container_styles = module_styles_by_container(ir.get("containers", []))
    gap = 28
    panel_w = (width - 48 - gap * (max(1, len(containers)) - 1)) / max(1, len(containers))
    parts = svg_header(width, height, ir.get("title", "数据流程（DFD）图"))
    pos: dict[str, tuple[float, float, float, float]] = {}
    panel_boxes: dict[str, tuple[float, float, float, float]] = {}
    for index, container in enumerate(containers):
        box = (24 + index * (panel_w + gap), 58, panel_w, 520)
        panel_boxes[str(container.get("id"))] = box
        parts.append(draw_container_panel(container, box, container_styles.get(str(container.get("id")))))
        place_nodes_in_panel(nodes_by_container.get(container.get("id"), []), box, pos, mode="vertical")

    bottom_external_groups = [
        group for group in external_groups
        if group.get("layout", {}).get("role") != "vertical_external"
    ]
    external_group_ids = {group.get("id") for group in bottom_external_groups}
    if bottom_external_groups:
        group = bottom_external_groups[0]
        group_label = group.get("label", "")
        if len(bottom_external_groups) > 1:
            group_label = "外部系统与数据资源"
        box = (150, 610, width - 300, 72)
        parts.append(draw_labeled_group(group_label, box, "#F0E5F4", "#8E44AD"))
        external_nodes = [
            node
            for group_item in bottom_external_groups
            for node in nodes_by_container.get(group_item.get("id"), [])
        ]
        if external_nodes:
            for group_item in bottom_external_groups:
                panel_boxes[str(group_item.get("id"))] = box
            gap = 18
            node_w = min(260, max(160, (box[2] - 180 - gap * (len(external_nodes) - 1)) / len(external_nodes)))
            total_w = node_w * len(external_nodes) + gap * (len(external_nodes) - 1)
            start_x = box[0] + max(70, (box[2] - total_w) / 2)
            for index, node in enumerate(external_nodes):
                pos[node["id"]] = (start_x + index * (node_w + gap), box[1] + 24, node_w, 32)

    vertical_external_ids: set[str] = set()
    if containers:
        first_container_id = containers[0].get("id")
        if first_container_id and len(nodes_by_container.get(first_container_id, [])) == 1:
            vertical_external_ids.add(str(first_container_id))
    container_by_node = {node.get("id"): node.get("container") for node in ir.get("nodes", [])}
    visible_edges = [edge for edge in dedupe_edges(ir.get("edges", [])) if edge.get("source") in pos and edge.get("target") in pos]
    visible_edges = merge_cross_module_edges(visible_edges, container_by_node, ir)
    visible_edges = merge_bidirectional_edges(visible_edges, ir)
    port_allocator = build_port_allocator(visible_edges, pos, container_by_node)
    channel_allocator = build_internal_channel_allocator(visible_edges, pos, container_by_node, {})
    obstacle_boxes_by_container: dict[str, list[tuple[float, float, float, float]]] = {}
    for node in ir.get("nodes", []):
        node_id = node.get("id")
        if node_id in pos:
            obstacle_boxes_by_container.setdefault(str(node.get("container")), []).append(pos[node_id])
    occupied_segments_by_container: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] = {}
    external_fanout_groups = build_external_fanout_groups(visible_edges, nodes, pos, external_group_ids)
    external_fanout_keys = bus_group_edge_keys(external_fanout_groups)
    for source_id, group_edges in external_fanout_groups.items():
        fanout_svg = draw_external_fanout_group(source_id, group_edges, pos, nodes, panel_boxes)
        parts.append(fanout_svg)
        occupied_segments_by_container.setdefault("__dfd__", []).extend(polyline_segments_from_svg(fanout_svg))
    for edge in visible_edges:
        if (edge.get("source"), edge.get("target")) in external_fanout_keys:
            continue
        if edge.get("source") in pos and edge.get("target") in pos:
            edge_svg = draw_dfd_edge(
                edge,
                pos,
                nodes,
                external_group_ids,
                vertical_external_ids,
                panel_boxes,
                port_allocator,
                channel_allocator,
                obstacle_boxes_by_container,
                occupied_segments_by_container,
            )
            parts.append(edge_svg)
            source_container = str(container_by_node.get(edge.get("source"), "__dfd__"))
            target_container = str(container_by_node.get(edge.get("target"), "__dfd__"))
            occupied_segments_by_container.setdefault(source_container, []).extend(polyline_segments_from_svg(edge_svg))
            if target_container != source_container:
                occupied_segments_by_container.setdefault(target_container, []).extend(polyline_segments_from_svg(edge_svg))
    for node in nodes.values():
        node_id = node.get("id")
        if node_id in pos:
            if external_groups and node.get("container") in external_group_ids:
                continue
            parts.append(draw_node(node, pos[node_id], container_styles.get(str(node.get("container")))))
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def render_docx_dfd_svg(ir: dict) -> str:
    width, height = ir.get("layout", {}).get("size", [1500, 860])
    nodes = {node["id"]: node for node in ir.get("nodes", [])}
    containers = list(ir.get("containers", []))
    nodes_by_container = group_nodes_by_container(ir)
    container_by_id = {str(container.get("id")): container for container in containers}
    container_styles = module_styles_by_container(containers)
    parts = svg_header(width, height, ir.get("title", "数据流程（DFD）示意图"))
    for header in ir.get("layout", {}).get("headers", []):
        parts.append(draw_dfd_header(header.get("label", ""), tuple(header.get("box", [0, 0, 0, 0])), header.get("fill", "#E6EEE6"), header.get("stroke", "#9AA99A")))

    boxes = {
        container.get("id"): tuple(container.get("layout", {}).get("box"))
        for container in containers
        if container.get("layout", {}).get("box")
    }
    pos: dict[str, tuple[float, float, float, float]] = {}
    for container in containers:
        box = boxes.get(container.get("id"))
        if not box:
            continue
        role = container.get("layout", {}).get("role")
        if role == "vertical_external":
            parts.append(draw_vertical_external_panel(container.get("label", ""), box))
        elif role == "bottom_resource":
            parts.append(draw_labeled_group(container.get("label", ""), box, "#E9DDF0", "#8E44AD"))
            subtitle = container.get("layout", {}).get("subtitle")
            if subtitle:
                parts.append(text(subtitle, box[0] + box[2] / 2, box[1] + 52, 14))
        else:
            parts.append(draw_container_panel(container, box, container_styles.get(str(container.get("id")))))

    place_configured_nodes(ir, pos)
    clamp_configured_nodes_to_containers(ir, pos, boxes)
    external_ids = {container.get("id") for container in containers if container.get("layout", {}).get("role") in {"bottom_resource", "vertical_external"}}
    bottom_resource_ids = {container.get("id") for container in containers if container.get("layout", {}).get("role") == "bottom_resource"}
    vertical_external_ids = {container.get("id") for container in containers if container.get("layout", {}).get("role") == "vertical_external"}
    if containers:
        first_container_id = containers[0].get("id")
        if first_container_id and len(nodes_by_container.get(first_container_id, [])) == 1:
            vertical_external_ids.add(first_container_id)
    container_by_node = {node.get("id"): node.get("container") for node in ir.get("nodes", [])}
    visible_edges = [edge for edge in dedupe_edges(ir.get("edges", [])) if edge.get("source") in pos and edge.get("target") in pos]
    visible_edges = merge_cross_module_edges(visible_edges, container_by_node, ir)
    visible_edges = merge_bidirectional_edges(visible_edges, ir)
    port_allocator = build_port_allocator(visible_edges, pos, container_by_node)
    channel_allocator = build_internal_channel_allocator(visible_edges, pos, container_by_node, {})
    obstacle_boxes_by_container: dict[str, list[tuple[float, float, float, float]]] = {}
    for node in ir.get("nodes", []):
        node_id = node.get("id")
        if node_id in pos and not node.get("layout", {}).get("hide_node"):
            obstacle_boxes_by_container.setdefault(str(node.get("container")), []).append(pos[node_id])
    occupied_segments_by_container: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] = {}
    fan_in_keys = fan_in_edge_keys(ir)
    for group_id in sorted({edge.get("route", {}).get("group") for edge in ir.get("edges", []) if edge.get("route", {}).get("type") == "fan_in"}):
        if group_id:
            group_svg = draw_fan_in_group(group_id, ir, pos, nodes)
            parts.append(group_svg)
            occupied_segments_by_container.setdefault("__dfd__", []).extend(polyline_segments_from_svg(group_svg))
    external_fanout_groups = build_external_fanout_groups(visible_edges, nodes, pos, external_ids)
    external_fanout_keys = bus_group_edge_keys(external_fanout_groups)
    for source_id, group_edges in external_fanout_groups.items():
        fanout_svg = draw_external_fanout_group(source_id, group_edges, pos, nodes, boxes)
        parts.append(fanout_svg)
        occupied_segments_by_container.setdefault("__dfd__", []).extend(polyline_segments_from_svg(fanout_svg))
    for edge in visible_edges:
        if (edge.get("source"), edge.get("target")) in fan_in_keys:
            continue
        if (edge.get("source"), edge.get("target")) in external_fanout_keys:
            continue
        if edge.get("source") in pos and edge.get("target") in pos:
            edge_svg = draw_docx_dfd_edge(
                edge,
                pos,
                nodes,
                external_ids,
                bottom_resource_ids,
                vertical_external_ids,
                boxes,
                port_allocator,
                channel_allocator,
                obstacle_boxes_by_container,
                occupied_segments_by_container,
            )
            parts.append(edge_svg)
            source_container = str(container_by_node.get(edge.get("source"), "__dfd__"))
            target_container = str(container_by_node.get(edge.get("target"), "__dfd__"))
            occupied_segments_by_container.setdefault(source_container, []).extend(polyline_segments_from_svg(edge_svg))
            if target_container != source_container:
                occupied_segments_by_container.setdefault(target_container, []).extend(polyline_segments_from_svg(edge_svg))
    for node in nodes.values():
        node_id = node.get("id")
        if node_id in pos and not node.get("layout", {}).get("hide_node"):
            parts.append(draw_node(node, pos[node_id], container_styles.get(str(node.get("container")))))
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def draw_dfd_header(label: str, box: tuple[float, float, float, float], fill: str, stroke: str) -> str:
    x, y, w, h = box
    return "\n".join([
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{stroke}" stroke-width="1.8"/>',
        f'<text x="{x + w / 2}" y="{y + 45}" text-anchor="middle" font-size="24" font-family="PingFang SC, Microsoft YaHei, sans-serif" font-weight="700">{esc(label)}</text>',
    ])


def draw_vertical_external_panel(label: str, box: tuple[float, float, float, float]) -> str:
    x, y, w, h = box
    chars = "".join(f'<tspan x="{x + w / 2}" dy="1.18em">{esc(ch)}</tspan>' for ch in label)
    return "\n".join([
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#D8F2D8" stroke="#2A8C2A" stroke-width="1.8"/>',
        f'<text text-anchor="middle" font-size="18" font-family="PingFang SC, Microsoft YaHei, sans-serif" font-weight="700" fill="#111111" x="{x + w / 2}" y="{y + 150}">{chars}</text>',
    ])


def place_configured_nodes(ir: dict, pos: dict[str, tuple[float, float, float, float]]) -> None:
    for node in ir.get("nodes", []):
        box = node.get("layout", {}).get("box")
        if box:
            pos[node["id"]] = tuple(box)


def clamp_configured_nodes_to_containers(
    ir: dict,
    pos: dict[str, tuple[float, float, float, float]],
    container_boxes: dict[str, tuple[float, float, float, float]],
) -> None:
    for node in ir.get("nodes", []):
        node_id = node.get("id")
        if node_id not in pos or node.get("layout", {}).get("hide_node"):
            continue
        container_box = container_boxes.get(node.get("container"))
        if not container_box:
            continue
        cx, cy, cw, ch = container_box
        x, y, w, h = pos[node_id]
        min_x = cx + 24
        max_x = cx + cw - w - 24
        min_y = cy + 64
        max_y = cy + ch - h - 16
        pos[node_id] = (
            min(max(x, min_x), max_x),
            min(max(y, min_y), max_y),
            w,
            h,
        )


def draw_docx_dfd_edge(
    edge: dict,
    pos: dict[str, tuple[float, float, float, float]],
    nodes: dict[str, dict],
    external_ids: set[str],
    bottom_resource_ids: set[str],
    vertical_external_ids: set[str],
    container_boxes: dict[str, tuple[float, float, float, float]],
    port_allocator: dict[tuple[str, str, str, str, str], tuple[int, int, float]],
    channel_allocator: dict[tuple[str, str], float] | None = None,
    obstacle_boxes_by_container: dict[str, list[tuple[float, float, float, float]]] | None = None,
    occupied_segments_by_container: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] | None = None,
) -> str:
    source = nodes.get(edge.get("source"), {})
    target = nodes.get(edge.get("target"), {})
    if (
        source.get("container") in external_ids
        or target.get("container") in external_ids
        or source.get("container") in vertical_external_ids
        or target.get("container") in vertical_external_ids
    ):
        if source.get("container") in bottom_resource_ids and edge.get("target") in pos:
            return draw_external_module_boundary_edge(
                pos[edge["source"]],
                pos[edge["target"]],
                without_edge_label(edge),
                True,
                container_boxes.get(source.get("container")),
                container_boxes.get(target.get("container")),
            )
        if source.get("container") in vertical_external_ids or target.get("container") in vertical_external_ids:
            return draw_vertical_external_edge(
                pos[edge["source"]],
                pos[edge["target"]],
                without_edge_label(edge),
                source.get("container") in vertical_external_ids,
                container_boxes.get(source.get("container")),
                container_boxes.get(target.get("container")),
            )
        return draw_external_module_boundary_edge(
            pos[edge["source"]],
            pos[edge["target"]],
            without_edge_label(edge),
            source.get("container") in external_ids,
            container_boxes.get(source.get("container")),
            container_boxes.get(target.get("container")),
        )
    route = edge.get("route", {})
    if route.get("hide_label"):
        return draw_edge(pos[edge["source"]], pos[edge["target"]], without_edge_label(edge))
    if route.get("type") == "side_detour":
        return draw_dfd_avoidance_edge(pos[edge["source"]], pos[edge["target"]], edge, side=route.get("side", "left"))
    if source.get("container") != target.get("container"):
        obstacle_boxes = (
            (obstacle_boxes_by_container or {}).get(str(source.get("container")), [])
            + (obstacle_boxes_by_container or {}).get(str(target.get("container")), [])
        )
        occupied_segments = (
            (occupied_segments_by_container or {}).get(str(source.get("container")), [])
            + (occupied_segments_by_container or {}).get(str(target.get("container")), [])
        )
        return draw_cross_module_edge_with_ports(pos[edge["source"]], pos[edge["target"]], without_edge_label(edge), port_allocator, obstacle_boxes, occupied_segments)
    container_id = str(source.get("container"))
    return draw_compound_internal_edge(
        pos[edge["source"]],
        pos[edge["target"]],
        edge,
        None,
        None,
        {},
        port_allocator,
        channel_allocator or {},
        (obstacle_boxes_by_container or {}).get(container_id, []),
        (occupied_segments_by_container or {}).get(container_id, []),
    )


def draw_dfd_internal_edge(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    edge: dict,
    port_allocator: dict[tuple[str, str, str, str, str], tuple[int, int, float]],
) -> str:
    source = str(edge.get("source"))
    target = str(edge.get("target"))
    source_side, target_side, source_port, target_port = plan_edge_ports(source, target, source_box, target_box, port_allocator)
    x1, y1 = source_port
    x2, y2 = target_port
    color, dash = EDGE_STYLE.get(edge.get("kind", "flow"), EDGE_STYLE["flow"])
    points = route_orthogonal_points(
        (x1, y1),
        (x2, y2),
        source_side,
        target_side,
        source_box,
        target_box,
        [],
    )
    marker = marker_for_points(color, points)
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5"{dash_attr} marker-end="url(#{marker})"/>'


def center_projection_axis(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    axis: str,
) -> float | None:
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    if axis == "x":
        source_center = sx + sw / 2
        target_center = tx + tw / 2
        if tx + 12 <= source_center <= tx + tw - 12:
            return source_center
        if sx + 12 <= target_center <= sx + sw - 12:
            return target_center
        overlap_start = max(sx, tx)
        overlap_end = min(sx + sw, tx + tw)
    else:
        source_center = sy + sh / 2
        target_center = ty + th / 2
        if ty + 10 <= source_center <= ty + th - 10:
            return source_center
        if sy + 10 <= target_center <= sy + sh - 10:
            return target_center
        overlap_start = max(sy, ty)
        overlap_end = min(sy + sh, ty + th)
    if overlap_start + 12 <= overlap_end - 12:
        return (overlap_start + overlap_end) / 2
    return None


def fan_in_edge_keys(ir: dict) -> set[tuple[str, str]]:
    keys: set[tuple[str, str]] = set()
    for edge in ir.get("edges", []):
        if edge.get("route", {}).get("type") == "fan_in":
            keys.add((edge.get("source"), edge.get("target")))
    return keys


def draw_fan_in_group(group_id: str, ir: dict, pos: dict[str, tuple[float, float, float, float]], nodes: dict[str, dict]) -> str:
    group_edges = [edge for edge in ir.get("edges", []) if edge.get("route", {}).get("type") == "fan_in" and edge.get("route", {}).get("group") == group_id]
    if not group_edges:
        return ""
    target_id = group_edges[0].get("target")
    target = pos.get(target_id)
    if not target:
        return ""
    tx, ty, tw, _th = target
    color, _dash = EDGE_STYLE["data"]
    marker = marker_for_color(color)
    input_count = len(group_edges)
    ports = evenly_spaced_ports(tx, tw, input_count)
    parts: list[str] = []
    for edge, port_x in zip(group_edges, ports):
        source = pos.get(edge.get("source"))
        if not source:
            continue
        sx, sy, sw, sh = source
        source_x = sx + sw / 2
        points = f"{source_x},{sy + sh} {source_x},{ty - 12} {port_x},{ty - 12} {port_x},{ty}"
        if abs(source_x - port_x) < 3:
            points = f"{source_x},{sy + sh} {port_x},{ty}"
        parts.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5" marker-end="url(#{marker})"/>')
    return "\n".join(parts)


def build_external_fanout_groups(
    edges: list[dict],
    nodes: dict[str, dict],
    pos: dict[str, tuple[float, float, float, float]],
    external_container_ids: set[str],
) -> dict[str, list[dict]]:
    buckets: dict[str, list[dict]] = {}
    for edge in edges:
        source_id = str(edge.get("source"))
        target_id = str(edge.get("target"))
        if source_id not in pos or target_id not in pos:
            continue
        source = nodes.get(source_id, {})
        target = nodes.get(target_id, {})
        if source.get("container") not in external_container_ids:
            continue
        if target.get("container") in external_container_ids:
            continue
        buckets.setdefault(source_id, []).append(edge)
    return {
        source_id: group
        for source_id, group in buckets.items()
        if len({str(edge.get("target")) for edge in group}) >= 2
    }


def draw_external_fanout_group(
    source_id: str,
    edges: list[dict],
    pos: dict[str, tuple[float, float, float, float]],
    nodes: dict[str, dict],
    container_boxes: dict[str, tuple[float, float, float, float]] | None = None,
) -> str:
    source_box = pos[source_id]
    targets = [str(edge.get("target")) for edge in edges if str(edge.get("target")) in pos]
    if not targets:
        return ""
    sx, sy, sw, _sh = source_box
    color, dash = EDGE_STYLE.get(edges[0].get("kind", "cross_container"), EDGE_STYLE["cross_container"])
    dash_attr = f' stroke-dasharray="{dash or "6 5"}"'
    marker = marker_for_color(color)
    container_boxes = container_boxes or {}
    source_container_id = str(nodes.get(source_id, {}).get("container"))
    source_container_box = container_boxes.get(source_container_id)
    if source_container_box:
        bus_y = max(24, source_container_box[1] - 18)
    else:
        bus_y = max(24, sy - 24)
    target_ports: list[tuple[float, float, float]] = []
    target_container_ids = sorted({
        str(nodes.get(target_id, {}).get("container"))
        for target_id in targets
        if nodes.get(target_id, {}).get("container") in container_boxes
    })
    if target_container_ids:
        for container_id in target_container_ids:
            cx, cy, cw, ch = container_boxes[container_id]
            port_x = cx + cw / 2
            port_y = cy + ch
            target_ports.append((port_x, port_x, port_y))
    else:
        for target_id in sorted(set(targets), key=lambda item: (pos[item][0], pos[item][1], item)):
            tx, ty, tw, th = pos[target_id]
            source_center_x = sx + sw / 2
            if tx + tw < source_center_x:
                target_side = "left"
            elif tx > source_center_x:
                target_side = "right"
            else:
                target_side = "left" if source_center_x <= tx + tw / 2 else "right"
            port_x = tx if target_side == "left" else tx + tw
            port_y = ty + th * (0.28 if target_side == "left" else 0.72)
            channel_x = tx - 18 if target_side == "left" else tx + tw + 18
            target_ports.append((channel_x, port_x, port_y))
    xs = [sx + sw / 2] + [item[0] for item in target_ports]
    parts = [
        f'<polyline points="{min(xs)},{bus_y} {max(xs)},{bus_y}" fill="none" stroke="{color}" stroke-width="1.5"{dash_attr}/>'
    ]
    for channel_x, port_x, port_y in target_ports:
        points = points_to_svg(simplify_points([(channel_x, bus_y), (channel_x, port_y), (port_x, port_y)]))
        parts.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5"{dash_attr} marker-end="url(#{marker})"/>')
    return "\n".join(parts)


def draw_external_module_boundary_edge(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    edge: dict,
    source_is_external_group: bool,
    source_container_box: tuple[float, float, float, float] | None,
    target_container_box: tuple[float, float, float, float] | None,
) -> str:
    color, dash = EDGE_STYLE.get(edge.get("kind", "cross_container"), EDGE_STYLE["cross_container"])
    dash_attr = f' stroke-dasharray="{dash or "6 5"}"'
    marker = marker_for_color(color)
    if source_is_external_group and target_container_box:
        sx, sy, sw, _sh = source_container_box or source_box
        tx, ty, tw, th = target_container_box
        source_x = min(max(target_box[0] + target_box[2] / 2, sx + 42), sx + sw - 42)
        target_x = min(max(source_x, tx + 42), tx + tw - 42)
        bus_y = max(24, sy - 18)
        target_y = ty + th
        points = points_to_svg(simplify_points([(source_x, bus_y), (target_x, bus_y), (target_x, target_y)]))
        return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5"{dash_attr} marker-end="url(#{marker})"/>'
    if (not source_is_external_group) and source_container_box and target_container_box:
        sx, sy, sw, sh = source_container_box
        tx, ty, tw, _th = target_container_box
        source_x = min(max(source_box[0] + source_box[2] / 2, sx + 42), sx + sw - 42)
        target_x = min(max(source_x, tx + 42), tx + tw - 42)
        bus_y = max(24, ty - 18)
        points = points_to_svg(simplify_points([(source_x, sy + sh), (source_x, bus_y), (target_x, bus_y)]))
        return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5"{dash_attr} marker-end="url(#{marker})"/>'
    return draw_external_group_edge(source_box, target_box, edge, source_is_external_group)


def evenly_spaced_ports(x: float, w: float, count: int) -> list[float]:
    if count <= 1:
        return [x + w / 2]
    start = x + w * 0.22
    end = x + w * 0.78
    step = (end - start) / (count - 1)
    return [start + index * step for index in range(count)]


def dedupe_edges(edges: list[dict]) -> list[dict]:
    seen: set[tuple[str, str, str]] = set()
    result: list[dict] = []
    for edge in edges:
        key = (str(edge.get("source", "")), str(edge.get("target", "")), str(edge.get("kind", "flow")))
        if key in seen:
            continue
        seen.add(key)
        result.append(edge)
    return result


def draw_dfd_avoidance_edge(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    edge: dict,
    side: str,
) -> str:
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    color, dash = EDGE_STYLE.get(edge.get("kind", "data"), EDGE_STYLE["data"])
    marker = marker_for_color(color)
    if side == "left":
        x1, y1 = sx, sy + sh / 2
        x2, y2 = tx, ty + th / 2
        # Use the narrow inner gutter left of the analysis nodes, avoiding both
        # the data-store cylinder and the target card.
        route_x = tx - 20
        points = f"{x1},{y1} {route_x},{y1} {route_x},{y2} {x2},{y2}"
    elif side == "right":
        x1, y1 = sx + sw / 2, sy + sh
        x2, y2 = min(max(x1, tx + 24), tx + tw - 24), ty
        points = f"{x1},{y1} {x2},{y2}"
    else:
        x1, y1 = sx + sw / 2, sy + sh
        x2, y2 = tx + 78, ty
        points = f"{x1},{y1} {x1},{y2} {x2},{y2}"
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    start_marker = f' marker-start="url(#{marker})"' if edge.get("bidirectional") else ""
    return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5"{dash_attr} marker-end="url(#{marker})"/>'


def group_nodes_by_container(ir: dict) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for node in ir.get("nodes", []):
        grouped.setdefault(node.get("container", ""), []).append(node)
    order = _edge_order(ir)
    for container_id, nodes in grouped.items():
        grouped[container_id] = sorted(nodes, key=lambda node: order.get(node.get("id", ""), 10_000))
    return grouped


def draw_container_panel(container: dict, box: tuple[float, float, float, float], style: dict[str, str] | None = None) -> str:
    x, y, w, h = box
    style = style or module_style_for_container(container)
    fill, stroke, title_color = style["section_fill"], style["section_stroke"], style["title_color"]
    return "\n".join([
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{fill}" stroke="{stroke}" stroke-width="2"/>',
        f'<rect x="{x}" y="{y}" width="{w}" height="42" rx="8" fill="{fill}" stroke="{stroke}" stroke-width="2"/>',
        f'<text x="{x + w / 2}" y="{y + 27}" text-anchor="middle" font-size="16" font-family="PingFang SC, Microsoft YaHei, sans-serif" font-weight="700" fill="{title_color}">{esc(container.get("label", ""))}</text>',
    ])


def draw_labeled_group(label: str, box: tuple[float, float, float, float], fill: str, stroke: str) -> str:
    x, y, w, h = box
    return "\n".join([
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{stroke}" stroke-width="2"/>',
        f'<text x="{x + w / 2}" y="{y + 31}" text-anchor="middle" font-size="18" font-family="PingFang SC, Microsoft YaHei, sans-serif" font-weight="700">{esc(label)}</text>',
    ])


def draw_plain_panel(label: str, box: tuple[float, float, float, float], title_size: int = 20) -> str:
    x, y, w, h = box
    return "\n".join([
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#ffffff" stroke="#111111" stroke-width="2.2"/>',
        f'<text x="{x + w / 2}" y="{y + 34}" text-anchor="middle" font-size="{title_size}" '
        f'font-family="PingFang SC, Microsoft YaHei, sans-serif" fill="#111111">{esc(label)}</text>',
    ])


def draw_plain_group(label: str, box: tuple[float, float, float, float], title_size: int = 22) -> str:
    x, y, w, h = box
    return "\n".join([
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#ffffff" stroke="#111111" stroke-width="2.2"/>',
        f'<text x="{x + w / 2}" y="{y + 43}" text-anchor="middle" font-size="{title_size}" '
        f'font-family="PingFang SC, Microsoft YaHei, sans-serif" fill="#111111">{esc(label)}</text>',
    ])


def draw_plain_node(node: dict, box: tuple[float, float, float, float]) -> str:
    x, y, w, h = box
    if w <= 76 and h >= 120:
        return (
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#ffffff" stroke="#111111" stroke-width="1.8"/>'
            f'{wrapped_text(node.get("label", ""), x + w / 2, y + h / 2, 18, 3)}'
        )
    if node.get("kind") == "external":
        return (
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#ffffff" stroke="#111111" stroke-width="1.8"/>'
            f'{wrapped_text(node.get("label", ""), x + w / 2, y + h / 2, 15, max(4, int(w / 15)))}'
        )
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#ffffff" stroke="#111111" stroke-width="1.8"/>'
        f'{wrapped_text(node.get("label", ""), x + w / 2, y + h / 2, 18, max(4, int(w / 22)))}'
    )


def place_internal_interface_nodes(
    containers: list[dict],
    nodes_by_container: dict[str, list[dict]],
    pos: dict[str, tuple[float, float, float, float]],
    external_box: tuple[float, float, float, float],
    system_box: tuple[float, float, float, float],
) -> None:
    external_container = first_external_container(containers, nodes_by_container)
    if external_container and "外部" in str(external_container.get("label", "")):
        external_nodes = nodes_by_container.get(external_container.get("id"), [])
    elif external_container:
        external_nodes = [node for node in nodes_by_container.get(external_container.get("id"), []) if node.get("kind") == "external"]
    else:
        external_nodes = []
    for index, node in enumerate(external_nodes):
        pos[node["id"]] = (external_box[0] + 20, external_box[1] + 95 + index * 92, external_box[2] - 40, 70)

    content_containers = [container for container in containers if not external_container or container.get("id") != external_container.get("id")]
    if len(content_containers) <= 1:
        content_nodes = []
        for container in content_containers:
            content_nodes.extend(nodes_by_container.get(container.get("id"), []))
        if not content_nodes and containers:
            content_nodes = [
                node
                for container in containers
                for node in nodes_by_container.get(container.get("id"), [])
                if node not in external_nodes
            ]
        place_single_system_interface_nodes(content_nodes, pos, system_box)
        return

    processing_nodes = nodes_by_container.get(content_containers[0].get("id"), []) if len(content_containers) >= 1 else []
    evaluation_nodes = nodes_by_container.get(content_containers[1].get("id"), []) if len(content_containers) >= 2 else []
    management_nodes = nodes_by_container.get(content_containers[-1].get("id"), []) if content_containers else []

    sx, sy, sw, _sh = system_box
    regular_processing = [node for node in processing_nodes if node.get("kind") != "data_store"]
    stores = [node for node in processing_nodes if node.get("kind") == "data_store"]
    processing_slots = [
        (sx + 40, sy + 95, 130, 72),
        (sx + 230, sy + 95, 135, 72),
        (sx + 470, sy + 95, 135, 72),
        (sx + 40, sy + 275, 130, 72),
    ]
    for node, box in zip(regular_processing, processing_slots):
        pos[node["id"]] = box
    for index, node in enumerate(stores):
        pos[node["id"]] = (sx + 340 + index * 150, sy + 210, 120, 48)

    evaluation_slots = [
        (sx + 340, sy + 300, 135, 78),
        (sx + 340, sy + 500, 135, 78),
    ]
    for node, box in zip(evaluation_nodes, evaluation_slots):
        pos[node["id"]] = box

    management_slots = [
        (sx + 40, sy + 500, 135, 78),
        (sx + sw - 85, sy + 285, 62, 210),
    ]
    for node, box in zip(management_nodes, management_slots):
        pos[node["id"]] = box


def first_external_container(containers: list[dict], nodes_by_container: dict[str, list[dict]]) -> dict | None:
    for container in containers:
        if "外部" in str(container.get("label", "")):
            return container
    for container in containers:
        if any(node.get("kind") == "external" for node in nodes_by_container.get(container.get("id"), [])):
            return container
    return None


def place_single_system_interface_nodes(
    nodes: list[dict],
    pos: dict[str, tuple[float, float, float, float]],
    system_box: tuple[float, float, float, float],
) -> None:
    if not nodes:
        return
    sx, sy, sw, _sh = system_box
    external_like = [node for node in nodes if node.get("kind") == "external"]
    modules = [node for node in nodes if node.get("kind") != "external"]
    for index, node in enumerate(external_like):
        pos[node["id"]] = (sx + 35, sy + 95 + index * 95, 135, 70)

    sink = select_sink_node(modules)
    remaining = [node for node in modules if node is not sink]
    center = select_center_node(remaining)
    remaining = [node for node in remaining if node is not center]
    bottom = remaining[-2:] if len(remaining) >= 2 else remaining[-1:]
    top = remaining[: max(0, len(remaining) - len(bottom))]
    top_slots = [
        (sx + 40, sy + 95, 135, 72),
        (sx + 230, sy + 95, 140, 72),
        (sx + 480, sy + 95, 140, 72),
    ]
    for node, box in zip(top, top_slots):
        pos[node["id"]] = box
    if center:
        pos[center["id"]] = (sx + 365, sy + 285, 140, 82)
    bottom_slots = [
        (sx + 40, sy + 500, 140, 78),
        (sx + 360, sy + 500, 145, 78),
    ]
    for node, box in zip(bottom, bottom_slots):
        pos[node["id"]] = box
    if sink:
        pos[sink["id"]] = (sx + sw - 85, sy + 285, 62, 210)


def select_sink_node(nodes: list[dict]) -> dict | None:
    if not nodes:
        return None
    for node in nodes:
        if "资源" in str(node.get("label", "")) or "管理" in str(node.get("label", "")):
            return node
    return nodes[-1]


def select_center_node(nodes: list[dict]) -> dict | None:
    if not nodes:
        return None
    for node in nodes:
        if "方案" in str(node.get("label", "")) or "计划" in str(node.get("label", "")):
            return node
    return nodes[len(nodes) // 2]


def draw_plain_edge(source_box: tuple[float, float, float, float], target_box: tuple[float, float, float, float], edge: dict) -> str:
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    x1, y1 = sx + sw, sy + sh / 2
    x2, y2 = tx, ty + th / 2
    if tx < sx:
        x1, y1 = sx, sy + sh / 2
        x2, y2 = tx + tw, ty + th / 2
    mid_x = (x1 + x2) / 2
    points = f"{x1},{y1} {mid_x},{y1} {mid_x},{y2} {x2},{y2}"
    label = ""
    if edge.get("label"):
        label = plain_edge_label_svg(str(edge.get("label")), (x1 + mid_x) / 2, y1 - 7)
    return f'<polyline points="{points}" fill="none" stroke="#111111" stroke-width="1.7" marker-end="url(#arrow-black)"/>{label}'


def plain_edge_label_svg(value: str, x: float, y: float) -> str:
    label = value if len(value) <= 10 else value[:9] + "…"
    width = max(36, len(label) * 9 + 12)
    return (
        f'<rect x="{x - width / 2}" y="{y - 16}" width="{width}" height="19" fill="#ffffff" fill-opacity="1"/>'
        f'<text x="{x}" y="{y}" text-anchor="middle" font-size="13" '
        f'font-family="PingFang SC, Microsoft YaHei, sans-serif" fill="#111111">{esc(label)}</text>'
    )


def node_is_group_background(node: dict, box: tuple[float, float, float, float]) -> bool:
    _x, _y, w, h = box
    return node.get("kind") in {"process", "component"} and w >= 320 and h >= 180


def layout_internal_panels(containers: list[dict]) -> list[tuple[float, float, float, float]]:
    if len(containers) <= 2:
        return [(24, 58, 300, 430), (360, 58, 710, 430)][: len(containers)]
    if len(containers) == 3:
        return [(24, 58, 230, 430), (286, 58, 430, 430), (748, 58, 328, 430)]
    # The topology style keeps the first context panel narrow, middle panels compact,
    # and the last management/reporting panel on the right like the reference drawing.
    return [
        (24, 58, 150, 430),
        (204, 58, 300, 430),
        (534, 58, 280, 430),
        (844, 58, 230, 430),
    ][: len(containers)]


def place_nodes_in_panel(
    nodes: list[dict],
    panel: tuple[float, float, float, float],
    pos: dict[str, tuple[float, float, float, float]],
    mode: str,
) -> None:
    if not nodes:
        return
    if place_dfd_semantic_nodes(nodes, panel, pos):
        return
    x, y, w, h = panel
    top = y + 72
    available_h = max(90, h - 110)
    if mode == "vertical" or w < 230:
        card_w = min(230, w - 48)
        card_h = 54
        gap = max(16, min(52, (available_h - card_h * len(nodes)) / max(1, len(nodes) - 1)))
        start_y = top if len(nodes) == 1 else top + max(0, (available_h - (card_h * len(nodes) + gap * (len(nodes) - 1))) / 2)
        for index, node in enumerate(nodes):
            pos[node["id"]] = (x + (w - card_w) / 2, start_y + index * (card_h + gap), card_w, card_h)
        return

    cols = 2 if len(nodes) > 2 and w >= 260 else 1
    card_w = (w - 52 - (cols - 1) * 18) / cols
    card_h = 52
    rows = (len(nodes) + cols - 1) // cols
    gap_y = max(16, min(44, (available_h - card_h * rows) / max(1, rows - 1)))
    start_y = top + max(0, (available_h - (card_h * rows + gap_y * (rows - 1))) / 2)
    for index, node in enumerate(nodes):
        col = index % cols
        row = index // cols
        pos[node["id"]] = (x + 26 + col * (card_w + 18), start_y + row * (card_h + gap_y), card_w, card_h)


def place_dfd_semantic_nodes(
    nodes: list[dict],
    panel: tuple[float, float, float, float],
    pos: dict[str, tuple[float, float, float, float]],
) -> bool:
    labels = {str(node.get("id")): str(node.get("label", "")) for node in nodes}
    center_nodes = [
        node for node in nodes
        if any(keyword in labels[str(node.get("id"))] for keyword in ["控制台", "分析评估"])
    ]
    if not center_nodes or len(nodes) < 3:
        return False
    x, y, w, h = panel
    card_w = min(230, w - 48)
    card_h = 54
    center_node = center_nodes[0]
    center_label = str(center_node.get("label", ""))
    center_ratio = 0.64 if "控制台" in center_label else 0.54
    center_y = y + h * center_ratio - card_h / 2
    pos[center_node["id"]] = (x + (w - card_w) / 2, center_y, card_w, card_h)

    others = [node for node in nodes if node.get("id") != center_node.get("id")]
    upper_keywords = ["容器", "运行规划", "模板", "采集", "报告模板"]
    lower_keywords = ["资源监控", "报告生成", "指标", "可视化"]
    upper = [node for node in others if any(keyword in str(node.get("label", "")) for keyword in upper_keywords)]
    lower = [node for node in others if node not in upper]
    if not upper:
        split = max(1, len(others) // 2)
        upper, lower = others[:split], others[split:]
    place_stack(upper, x, y + 78, w, card_w, card_h, center_y - (y + 92) - 18, pos)
    place_stack(lower, x, center_y + card_h + 26, w, card_w, card_h, y + h - (center_y + card_h + 42), pos)
    return True


def place_stack(
    nodes: list[dict],
    panel_x: float,
    start_y: float,
    panel_w: float,
    card_w: float,
    card_h: float,
    available_h: float,
    pos: dict[str, tuple[float, float, float, float]],
) -> None:
    if not nodes:
        return
    gap = max(12, min(34, (available_h - card_h * len(nodes)) / max(1, len(nodes) - 1)))
    for index, node in enumerate(nodes):
        pos[node["id"]] = (panel_x + (panel_w - card_w) / 2, start_y + index * (card_h + gap), card_w, card_h)


def short_edge_label(edge: dict, limit: int) -> dict:
    label = str(edge.get("label") or "")
    if len(label) <= limit:
        return edge
    shortened = dict(edge)
    shortened["label"] = label[: max(1, limit - 1)] + "…"
    return shortened


def sparse_edge_label(edge: dict, limit: int) -> dict:
    label = str(edge.get("label") or "")
    if len(label) > limit:
        stripped = dict(edge)
        stripped["label"] = ""
        return stripped
    return edge


def without_edge_label(edge: dict) -> dict:
    stripped = dict(edge)
    stripped["label"] = ""
    return stripped


def solid_internal_edge(edge: dict) -> dict:
    solid = dict(edge)
    if solid.get("kind") == "control":
        solid["kind"] = "flow"
    if solid.get("kind") not in {"data", "feedback", "loop"}:
        solid["kind"] = "flow"
    return solid


def readable_cross_label(edge: dict) -> dict:
    label = str(edge.get("label") or "")
    if edge.get("kind") == "feedback" or len(label) > 6:
        return without_edge_label(edge)
    return edge


def profiled_cross_edge(edge: dict, ir: dict) -> dict:
    profiled = dict(edge)
    if is_sequence_like_diagram(ir) and profiled.get("kind") == "cross_container":
        profiled["kind"] = "flow"
    return profiled


def is_sequence_like_diagram(ir: dict) -> bool:
    text = f"{ir.get('diagram_type', '')} {ir.get('title', '')}"
    return any(keyword in text for keyword in ["时序", "交互", "sequence"])


def split_edges_by_container(ir: dict) -> tuple[list[dict], list[dict]]:
    container_by_node = {node.get("id"): node.get("container") for node in ir.get("nodes", [])}
    internal: list[dict] = []
    cross: list[dict] = []
    for edge in ir.get("edges", []):
        source_container = container_by_node.get(edge.get("source"))
        target_container = container_by_node.get(edge.get("target"))
        if source_container and source_container == target_container:
            internal.append(edge)
        else:
            cross.append(edge)
    return internal, cross


def lane_index_by_container(lanes: list[dict]) -> dict[str, int]:
    return {str(lane.get("id")): index for index, lane in enumerate(lanes)}


def build_layered_swimlane_positions(
    ir: dict,
    lanes: list[dict],
    layout: dict[str, float],
    layout_engine: str = "auto",
) -> dict[str, tuple[float, float, float, float]]:
    """Layered architecture-flow layout: fixed containers, local module flow layout inside each lane."""
    if layout_engine == "elk":
        elk_result = elk_swimlane_positions(ir, lanes, layout)
        if elk_result:
            return elk_result
        raise RuntimeError("ELK layout requested but elkjs layout failed. Run npm install in dataset_build/architecture flowchart.")

    result: dict[str, tuple[float, float, float, float]] = {}
    nodes_by_container = group_nodes_by_container(ir)
    lane_map = lane_index_by_container(lanes)
    internal_edges, _cross_edges = split_edges_by_container(ir)
    edges_by_container: dict[str, list[dict]] = {}
    for edge in internal_edges:
        source = edge.get("source")
        source_node = next((node for node in ir.get("nodes", []) if node.get("id") == source), None)
        if source_node:
            edges_by_container.setdefault(source_node.get("container", ""), []).append(edge)

    for lane in lanes:
        container_id = lane.get("id")
        lane_index = lane_map.get(container_id, 0)
        lane_box = (lane_x(lane_index, layout), LANE_Y, layout["lane_w"], LANE_H)
        content_box = (lane_box[0] + 28, lane_box[1] + 70, lane_box[2] - 56, lane_box[3] - 96)
        lane_nodes = nodes_by_container.get(container_id, [])
        lane_edges = edges_by_container.get(container_id, [])
        local = graphviz_local_layout_experimental(lane_nodes, lane_edges, content_box)
        if not local:
            local = fallback_local_layout(lane_nodes, lane_edges, content_box)
        else:
            local = resolve_local_overlaps(local, content_box, gap=14)
            if has_box_overlaps(local, gap=8):
                local = fallback_local_layout(lane_nodes, lane_edges, content_box)
        # Experiment: keep Graphviz's rank/order decisions as intact as possible.
        # The production renderer applies grid-oriented post-passes; this copy is
        # for comparing a more Graphviz-native local module layout.
        result.update(local)

    bus_nodes = [node for node in ir.get("nodes", []) if node.get("kind") == "bus"]
    for index, node in enumerate(bus_nodes):
        result[node.get("id")] = (MARGIN + 150, BUS_Y + 13 + index * 40, WIDTH - MARGIN * 2 - 300, 34)
    return result


def normalize_loop_row_positions(
    pos: dict[str, tuple[float, float, float, float]],
    edges: list[dict],
    content_box: tuple[float, float, float, float],
) -> None:
    loop_edges = [edge for edge in edges if edge.get("kind") == "loop" and edge.get("source") in pos and edge.get("target") in pos]
    if len(loop_edges) < 2:
        return
    components = edge_components(loop_edges)
    for component in components:
        if len(component) < 3:
            continue
        boxes = [pos[node_id] for node_id in component if node_id in pos]
        if len(boxes) < 3:
            continue
        content_x, content_y, content_w, content_h = content_box
        target_y = sorted(box[1] for box in boxes)[len(boxes) // 2]
        old_slots = {node_id: pos[node_id] for node_id in component}
        ordered = ordered_loop_component(component, loop_edges, pos)
        ordered = [node_id for node_id in ordered if node_id in pos]
        widths = [pos[node_id][2] for node_id in ordered]
        heights = [pos[node_id][3] for node_id in ordered]
        slot_gap = 18
        total_w = sum(widths) + slot_gap * max(0, len(ordered) - 1)
        if total_w > content_w:
            continue
        start_x = content_x + max(0, (content_w - total_w) / 2)
        target_y = clamp(target_y, content_y + 4, content_y + content_h - max(heights) - 4)
        desired_slots = []
        cursor_x = start_x
        for width, height in zip(widths, heights):
            desired_slots.append((cursor_x, target_y, width, height))
            cursor_x += width + slot_gap
        displaced: list[str] = []
        for node_id, desired in zip(ordered, desired_slots):
            for other_id, other_box in list(pos.items()):
                if other_id in component or other_id in displaced:
                    continue
                if boxes_overlap(desired, other_box, gap=8):
                    displaced.append(other_id)
            pos[node_id] = desired
        freed = [box for node_id, box in old_slots.items() if abs(box[1] - target_y) > 2]
        for other_id, slot in zip(displaced, freed):
            x, y, w, h = pos[other_id]
            pos[other_id] = (slot[0], slot[1], w, h)
        resolve_local_overlaps_in_place(pos, content_box, fixed=set(component))


def ordered_loop_component(
    component: set[str],
    loop_edges: list[dict],
    pos: dict[str, tuple[float, float, float, float]],
) -> list[str]:
    nodes = [node_id for node_id in component if node_id in pos]
    current = sorted(nodes, key=lambda node_id: (pos[node_id][0], node_id))
    if len(nodes) > 6:
        return current
    relevant_edges = [
        (str(edge.get("source")), str(edge.get("target")))
        for edge in loop_edges
        if str(edge.get("source")) in component and str(edge.get("target")) in component
    ]
    if not relevant_edges:
        return current
    current_rank = {node_id: index for index, node_id in enumerate(current)}
    best_order = current
    best_cost = float("inf")
    for candidate in itertools.permutations(current):
        rank = {node_id: index for index, node_id in enumerate(candidate)}
        cost = 0.0
        for edge_index, (source, target) in enumerate(relevant_edges):
            delta = rank[target] - rank[source]
            if delta > 0:
                cost += max(0, delta - 1) * 25
                if delta == 1:
                    cost -= 4 / (edge_index + 1)
            else:
                cost += 70 + abs(delta) * 10
                cost += 6 / (edge_index + 1)
        cost += sum(abs(rank[node_id] - current_rank[node_id]) for node_id in current) * 0.5
        if cost < best_cost:
            best_cost = cost
            best_order = list(candidate)
    return best_order


def reduce_adjacent_row_crossings_in_place(
    pos: dict[str, tuple[float, float, float, float]],
    edges: list[dict],
) -> None:
    """Barycenter pass for grid-like local layouts.

    The renderer keeps modules visually gridded, so edge readability depends on
    adjacent rows sharing the same left-to-right order as their dependencies.
    This pass swaps row slots before routing so A->right-down and B->left-down
    pairs become vertical/direct connectors instead of crossed elbows.
    """
    rows = local_layout_rows(pos)
    if len(rows) < 2:
        return
    for _ in range(2):
        for row_index in range(1, len(rows)):
            reorder_row_by_neighbors(pos, rows, row_index, edges, use_predecessors=True)
        for row_index in range(len(rows) - 2, -1, -1):
            reorder_row_by_neighbors(pos, rows, row_index, edges, use_predecessors=False)


def local_layout_rows(pos: dict[str, tuple[float, float, float, float]]) -> list[list[str]]:
    ordered = sorted(pos.items(), key=lambda item: (item[1][1], item[1][0], item[0]))
    rows: list[list[str]] = []
    row_y: list[float] = []
    for node_id, box in ordered:
        if not rows or abs(box[1] - row_y[-1]) > 12:
            rows.append([node_id])
            row_y.append(box[1])
        else:
            rows[-1].append(node_id)
            row_y[-1] = (row_y[-1] * (len(rows[-1]) - 1) + box[1]) / len(rows[-1])
    for row in rows:
        row.sort(key=lambda node_id: (pos[node_id][0], node_id))
    return rows


def reorder_row_by_neighbors(
    pos: dict[str, tuple[float, float, float, float]],
    rows: list[list[str]],
    row_index: int,
    edges: list[dict],
    use_predecessors: bool,
) -> None:
    row = rows[row_index]
    if len(row) < 2:
        return
    node_to_row = {node_id: index for index, ids in enumerate(rows) for node_id in ids}
    scores: dict[str, list[float]] = {node_id: [] for node_id in row}
    for edge in edges:
        source = str(edge.get("source"))
        target = str(edge.get("target"))
        if source not in pos or target not in pos:
            continue
        source_row = node_to_row.get(source)
        target_row = node_to_row.get(target)
        if source_row is None or target_row is None or source_row == target_row:
            continue
        if use_predecessors and target in scores and source_row < row_index:
            sx, _sy, sw, _sh = pos[source]
            scores[target].append(sx + sw / 2)
        elif not use_predecessors and source in scores and target_row > row_index:
            tx, _ty, tw, _th = pos[target]
            scores[source].append(tx + tw / 2)
    if not any(values for values in scores.values()):
        return
    current_order = {node_id: index for index, node_id in enumerate(row)}
    ordered = sorted(
        row,
        key=lambda node_id: (
            sum(scores[node_id]) / len(scores[node_id]) if scores[node_id] else pos[node_id][0] + pos[node_id][2] / 2,
            current_order[node_id],
        ),
    )
    if ordered == row:
        return
    slots = sorted((pos[node_id] for node_id in row), key=lambda box: box[0])
    for node_id, slot in zip(ordered, slots):
        _old_x, old_y, old_w, old_h = pos[node_id]
        pos[node_id] = (slot[0], old_y, old_w, old_h)
    rows[row_index] = ordered


def edge_components(edges: list[dict]) -> list[set[str]]:
    parent: dict[str, str] = {}

    def find(value: str) -> str:
        parent.setdefault(value, value)
        if parent[value] != value:
            parent[value] = find(parent[value])
        return parent[value]

    def union(a: str, b: str) -> None:
        parent[find(b)] = find(a)

    for edge in edges:
        source = str(edge.get("source"))
        target = str(edge.get("target"))
        union(source, target)
    groups: dict[str, set[str]] = {}
    for node_id in parent:
        groups.setdefault(find(node_id), set()).add(node_id)
    return list(groups.values())


def resolve_local_overlaps_in_place(
    pos: dict[str, tuple[float, float, float, float]],
    content_box: tuple[float, float, float, float],
    fixed: set[str],
) -> None:
    cx, cy, _cw, ch = content_box
    ordered = sorted(pos.items(), key=lambda item: (item[1][1], item[1][0], item[0]))
    placed: list[tuple[str, tuple[float, float, float, float]]] = []
    for node_id, box in ordered:
        x, y, w, h = box
        if node_id not in fixed:
            changed = True
            while changed:
                changed = False
                for _other_id, other in placed:
                    if boxes_overlap((x, y, w, h), other, 8):
                        y = other[1] + other[3] + 10
                        changed = True
            y = min(max(y, cy), cy + ch - h)
            pos[node_id] = (x, y, w, h)
        placed.append((node_id, pos[node_id]))


def elk_swimlane_positions(
    ir: dict,
    lanes: list[dict],
    layout: dict[str, float],
) -> dict[str, tuple[float, float, float, float]]:
    node_bin = shutil.which("node")
    if not node_bin or not lanes:
        return {}
    helper = Path(__file__).resolve().with_name("layout_swimlane_elk.mjs")
    if not helper.exists():
        return {}
    payload = {
        "ir": ir,
        "laneContentWidth": layout["lane_w"] - 56,
        "laneContentHeight": LANE_H - 96,
    }
    try:
        completed = subprocess.run(
            [node_bin, str(helper)],
            input=json.dumps(payload, ensure_ascii=False),
            check=True,
            capture_output=True,
            text=True,
            timeout=20,
        )
        raw_positions = json.loads(completed.stdout)
    except Exception:
        return {}
    if not isinstance(raw_positions, dict):
        return {}

    lane_map = lane_index_by_container(lanes)
    result: dict[str, tuple[float, float, float, float]] = {}
    for node in ir.get("nodes", []):
        node_id = str(node.get("id"))
        item = raw_positions.get(node_id)
        lane_index = lane_map.get(node.get("container"))
        if not isinstance(item, dict) or lane_index is None:
            continue
        lane_left = lane_x(lane_index, layout)
        content_x = lane_left + 28
        content_y = LANE_Y + 70
        w = float(item.get("width", 140))
        h = float(item.get("height", 46))
        x = content_x + float(item.get("x", 0))
        y = content_y + float(item.get("y", 0))
        max_x = content_x + layout["lane_w"] - 56 - w
        max_y = content_y + LANE_H - 96 - h
        result[node_id] = (min(max(content_x, x), max_x), min(max(content_y, y), max_y), w, h)

    bus_nodes = [node for node in ir.get("nodes", []) if node.get("kind") == "bus"]
    for index, node in enumerate(bus_nodes):
        result[node.get("id")] = (MARGIN + 150, BUS_Y + 13 + index * 40, WIDTH - MARGIN * 2 - 300, 34)
    lane_container_ids = {lane.get("id") for lane in lanes}
    lane_node_count = len([
        node for node in ir.get("nodes", [])
        if node.get("kind") != "bus" and node.get("container") in lane_container_ids
    ])
    return result if len(result) >= lane_node_count else {}


def graphviz_local_layout(
    nodes: list[dict],
    edges: list[dict],
    content_box: tuple[float, float, float, float],
) -> dict[str, tuple[float, float, float, float]]:
    dot_bin = shutil.which("dot")
    # Dense module inventories are better rendered as structured grids; local
    # Graphviz is reserved for small flow-like subgraphs with enough edges.
    has_loop = any(edge.get("kind") == "loop" for edge in edges)
    if not dot_bin or len(nodes) < 2 or len(nodes) > 24 or len(edges) < max(1, len(nodes) // 2):
        return {}
    if len(nodes) > 8 and not has_loop:
        return {}
    node_ids = [str(node.get("id")) for node in nodes]
    lines = [
        "digraph G {",
        '  graph [rankdir=TB, margin=0, nodesep=0.4, ranksep=0.5, splines=ortho];',
        '  node [shape=box, style="rounded,filled", fillcolor="#F8FBFF", color="#1D7FE2", width=1.2, height=0.42, fixedsize=false, fontsize=10];',
        '  edge [arrowsize=0.7];',
    ]
    for node_id in node_ids:
        lines.append(f"  {quote_dot_id(node_id)};")
    for edge in edges:
        source = str(edge.get("source"))
        target = str(edge.get("target"))
        if source in node_ids and target in node_ids:
            lines.append(f"  {quote_dot_id(source)} -> {quote_dot_id(target)};")
    lines.append("}")
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".dot", encoding="utf-8", delete=False) as tmp:
            tmp.write("\n".join(lines))
            tmp_path = Path(tmp.name)
        completed = subprocess.run([dot_bin, "-Tplain", str(tmp_path)], check=True, capture_output=True, text=True)
    except Exception:
        return {}
    finally:
        try:
            tmp_path.unlink()  # type: ignore[name-defined]
        except Exception:
            pass

    plain_nodes: dict[str, tuple[float, float]] = {}
    graph_w = 1.0
    graph_h = 1.0
    for line in completed.stdout.splitlines():
        parts = line.split()
        if not parts:
            continue
        if parts[0] == "graph" and len(parts) >= 4:
            graph_w = max(float(parts[2]), 0.1)
            graph_h = max(float(parts[3]), 0.1)
        elif parts[0] == "node" and len(parts) >= 4:
            plain_nodes[parts[1]] = (float(parts[2]), float(parts[3]))
    if not plain_nodes:
        return {}

    x, y, w, h = content_box
    dense_cols = 3 if len(nodes) >= 9 and w > 330 else (2 if len(nodes) > 6 and w > 240 else 1)
    card_w = min(170, max(108, (w - (dense_cols - 1) * 18) / dense_cols))
    card_h = 56 if any(node.get("kind") == "data_store" for node in nodes) else 44
    scale_x = max(1, w - card_w) / graph_w
    scale_y = max(1, h - card_h) / graph_h
    scale = min(scale_x, scale_y)
    used_w = graph_w * scale + card_w
    used_h = graph_h * scale + card_h
    offset_x = x + max(0, (w - used_w) / 2)
    offset_y = y + max(0, (h - used_h) / 2)
    result = {}
    for node in nodes:
        node_id = str(node.get("id"))
        if node_id not in plain_nodes:
            continue
        gx, gy = plain_nodes[node_id]
        px = offset_x + gx * scale
        py = offset_y + (graph_h - gy) * scale
        result[node_id] = (px, py, card_w, card_h)
    return resolve_local_overlaps(result, content_box)


def graphviz_local_layout_experimental(
    nodes: list[dict],
    edges: list[dict],
    content_box: tuple[float, float, float, float],
) -> dict[str, tuple[float, float, float, float]]:
    dot_bin = shutil.which("dot")
    if not dot_bin or not nodes:
        return {}
    node_ids = [str(node.get("id")) for node in nodes]
    linked_ids = {
        str(endpoint)
        for edge in edges
        for endpoint in [edge.get("source"), edge.get("target")]
        if str(endpoint) in node_ids
    }
    if len(nodes) >= 4 and len(linked_ids) < max(2, len(nodes) // 3):
        return {}

    lines = [
        "digraph G {",
        '  graph [rankdir=TB, margin=0, nodesep=0.34, ranksep=0.42, splines=ortho, ordering=out];',
        '  node [shape=box, style="rounded,filled", fillcolor="#F8FBFF", color="#1D7FE2", width=1.25, height=0.46, fixedsize=false, fontsize=10];',
        '  edge [arrowsize=0.6, weight=2];',
    ]
    for node_id in node_ids:
        lines.append(f"  {quote_dot_id(node_id)};")
    for edge in edges:
        source = str(edge.get("source"))
        target = str(edge.get("target"))
        if source in node_ids and target in node_ids:
            weight = 4 if edge.get("kind") in {"flow", "loop"} else 2
            constraint = "false" if edge.get("kind") == "feedback" else "true"
            lines.append(f"  {quote_dot_id(source)} -> {quote_dot_id(target)} [weight={weight}, constraint={constraint}];")
    lines.append("}")
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".dot", encoding="utf-8", delete=False) as tmp:
            tmp.write("\n".join(lines))
            tmp_path = Path(tmp.name)
        completed = subprocess.run([dot_bin, "-Tplain", str(tmp_path)], check=True, capture_output=True, text=True)
    except Exception:
        return {}
    finally:
        try:
            tmp_path.unlink()  # type: ignore[name-defined]
        except Exception:
            pass

    plain_nodes: dict[str, tuple[float, float, float, float]] = {}
    graph_w = 1.0
    graph_h = 1.0
    for line in completed.stdout.splitlines():
        parts = line.split()
        if not parts:
            continue
        if parts[0] == "graph" and len(parts) >= 4:
            graph_w = max(float(parts[2]), 0.1)
            graph_h = max(float(parts[3]), 0.1)
        elif parts[0] == "node" and len(parts) >= 6:
            plain_nodes[parts[1]] = (float(parts[2]), float(parts[3]), float(parts[4]), float(parts[5]))
    if not plain_nodes:
        return {}

    x, y, w, h = content_box
    card_w = min(178, max(112, w * 0.34 if len(nodes) >= 6 else w * 0.42))
    card_h = 56 if any(node.get("kind") == "data_store" for node in nodes) else 44
    scale_x = max(1, w - card_w) / graph_w
    scale_y = max(1, h - card_h) / graph_h
    scale = min(scale_x, scale_y)
    used_w = graph_w * scale + card_w
    used_h = graph_h * scale + card_h
    offset_x = x + max(0, (w - used_w) / 2)
    offset_y = y + max(0, (h - used_h) / 2)
    result = {}
    for node in nodes:
        node_id = str(node.get("id"))
        if node_id not in plain_nodes:
            continue
        gx, gy, _gw, _gh = plain_nodes[node_id]
        px = offset_x + gx * scale
        py = offset_y + (graph_h - gy) * scale
        result[node_id] = (px, py, card_w, card_h)
    return result


def fallback_local_layout(
    nodes: list[dict],
    edges: list[dict],
    content_box: tuple[float, float, float, float],
) -> dict[str, tuple[float, float, float, float]]:
    x, y, w, h = content_box
    order = edge_order_for_nodes(nodes, edges)
    ordered = sorted(nodes, key=lambda node: order.get(node.get("id", ""), 10_000))
    cols = 3 if len(ordered) > 12 and w > 330 else (2 if len(ordered) > 5 and w > 230 else 1)
    card_w = (w - (cols - 1) * 18) / cols
    card_w = min(170, max(105, card_w))
    card_h = 56 if any(node.get("kind") == "data_store" for node in ordered) else 44
    rows = max(1, (len(ordered) + cols - 1) // cols)
    row_gap = max(16, min(44, (h - card_h * rows) / max(1, rows - 1)))
    total_h = card_h * rows + row_gap * (rows - 1)
    start_y = y + max(0, (h - total_h) / 2)
    result = {}
    for index, node in enumerate(ordered):
        col = index % cols
        row = index // cols
        px = x + (w - (card_w * cols + 18 * (cols - 1))) / 2 + col * (card_w + 18)
        py = start_y + row * (card_h + row_gap)
        result[node.get("id")] = (px, py, card_w, card_h)
    return resolve_local_overlaps(result, content_box)


def resolve_local_overlaps(
    boxes: dict[str, tuple[float, float, float, float]],
    content_box: tuple[float, float, float, float],
    gap: float = 12,
) -> dict[str, tuple[float, float, float, float]]:
    """Deterministic post-layout collision pass for the actual SVG node boxes."""
    if len(boxes) <= 1:
        return boxes
    cx, cy, _cw, ch = content_box
    ordered = sorted(boxes.items(), key=lambda item: (item[1][1], item[1][0]))
    placed: list[tuple[str, tuple[float, float, float, float]]] = []
    for node_id, box in ordered:
        x, y, w, h = box
        changed = True
        while changed:
            changed = False
            for _other_id, other in placed:
                if boxes_overlap((x, y, w, h), other, gap):
                    y = other[1] + other[3] + gap
                    changed = True
        placed.append((node_id, (x, y, w, h)))
    max_bottom = max(y + h for _node_id, (_x, y, _w, h) in placed)
    overflow = max(0, max_bottom - (cy + ch))
    if overflow:
        placed = [(node_id, (x, max(cy, y - overflow), w, h)) for node_id, (x, y, w, h) in placed]
    return {node_id: box for node_id, box in placed}


def boxes_overlap(
    a: tuple[float, float, float, float],
    b: tuple[float, float, float, float],
    gap: float,
) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw + gap <= bx or bx + bw + gap <= ax or ay + ah + gap <= by or by + bh + gap <= ay)


def has_box_overlaps(
    boxes: dict[str, tuple[float, float, float, float]],
    gap: float = 8,
) -> bool:
    values = list(boxes.values())
    for index, box in enumerate(values):
        for other in values[index + 1:]:
            if boxes_overlap(box, other, gap):
                return True
    return False


def edge_order_for_nodes(nodes: list[dict], edges: list[dict]) -> dict[str, int]:
    order: dict[str, int] = {}
    counter = 0
    for edge in edges:
        for endpoint in [edge.get("source"), edge.get("target")]:
            if endpoint and endpoint not in order:
                order[endpoint] = counter
                counter += 1
    for node in nodes:
        node_id = node.get("id")
        if node_id and node_id not in order:
            order[node_id] = counter
            counter += 1
    return order


def draw_swimlane_cross_edge(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    edge: dict,
    source_lane: int,
    target_lane: int,
    layout: dict[str, float],
    port_allocator: dict[tuple[str, str, str, str, str], tuple[int, int, float]] | None = None,
    cross_channel_allocator: dict[tuple[str, str], tuple[int, int]] | None = None,
    source_obstacles: list[tuple[float, float, float, float]] | None = None,
    source_occupied_segments: list[tuple[tuple[float, float], tuple[float, float]]] | None = None,
) -> str:
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    color, dash = EDGE_STYLE.get(edge.get("kind", "cross_container"), EDGE_STYLE["cross_container"])
    marker = marker_for_color(color)
    if edge.get("kind") == "feedback":
        return draw_swimlane_feedback_edge(source_box, target_box, edge, source_lane, target_lane, layout)
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    if edge.get("kind") in {"data", "cross_container"} and (ty >= BUS_Y - 4 or sy >= BUS_Y - 4):
        bus_dash_attr = dash_attr or ' stroke-dasharray="6 5"'
        if ty >= BUS_Y - 4:
            channel_x = lane_x(source_lane, layout) + layout["lane_w"] - 18
            source_x = sx + sw / 2
            source_y = sy + sh
            stub_y = bus_stub_y(source_x, channel_x, min(BUS_Y - 10, source_y + 14), source_occupied_segments or [])
            points = points_to_svg(simplify_points([
                (source_x, source_y),
                (source_x, stub_y),
                (channel_x, stub_y),
                (channel_x, ty),
            ]))
        else:
            channel_x = lane_x(target_lane, layout) + layout["lane_w"] - 18
            points = points_to_svg(simplify_points([
                (channel_x, sy),
                (channel_x, ty + th / 2),
                (tx + tw, ty + th / 2),
            ]))
        marker = marker_for_points(color, points)
        return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5"{bus_dash_attr} marker-end="url(#{marker})"/>'
    if target_lane >= source_lane:
        source_side, target_side = "right", "left"
        x1, y1 = sx + sw, sy + sh / 2
        x2, y2 = tx, ty + th / 2
        source_boundary = cross_boundary_x(source_lane, 1, layout)
        target_boundary = cross_boundary_x(target_lane, -1, layout)
    else:
        source_side, target_side = "left", "right"
        x1, y1 = sx, sy + sh / 2
        x2, y2 = tx + tw, ty + th / 2
        source_boundary = cross_boundary_x(source_lane, -1, layout)
        target_boundary = cross_boundary_x(target_lane, 1, layout)
    if port_allocator is not None:
        source = str(edge.get("source"))
        target = str(edge.get("target"))
        x1, y1 = allocated_port(source, source_box, source_side, "out", source, target, port_allocator)
        x2, y2 = allocated_port(target, target_box, target_side, "in", source, target, port_allocator)
    lane_offset = cross_lane_port_offset(edge, cross_channel_allocator)
    if abs(lane_offset) > 0.5:
        if source_side in {"left", "right"}:
            y1 = clamp(y1 + lane_offset, sy + 10, sy + sh - 10)
        if target_side in {"left", "right"}:
            y2 = clamp(y2 + lane_offset, ty + 10, ty + th - 10)
    center_x1, center_y1 = side_center_port(source_box, source_side)
    center_x2, center_y2 = side_center_port(target_box, target_side)
    if cross_centerline_feasible(center_x1, center_y1, center_x2, center_y2, source_lane, target_lane, layout) and not horizontal_corridor_blocked(center_x1, center_y1, center_x2, center_y2, source_box, target_box, source_obstacles or []):
        points = center_port_cross_points(center_x1, center_y1, center_x2, center_y2)
        marker = marker_for_points(color, points)
        return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5"{dash_attr} marker-end="url(#{marker})"/>'
    if abs(y1 - y2) > 96:
        points = boundary_cross_module_points(source_box, target_box, source_lane, target_lane, layout, edge, cross_channel_allocator)
        marker = marker_for_points(color, points)
        start_marker = f' marker-start="url(#{marker})"' if edge.get("bidirectional") else ""
        return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5"{dash_attr}{start_marker} marker-end="url(#{marker})"/>'
    if abs(y1 - y2) < 8:
        points = f"{x1},{y1} {x2},{y2}"
    else:
        channel_x = cross_channel_x(source_lane, target_lane, layout, edge, cross_channel_allocator)
        if channel_x is not None:
            source_boundary = target_boundary = channel_x
        points = f"{x1},{y1} {source_boundary},{y1} {source_boundary},{y2} {target_boundary},{y2} {x2},{y2}"
    marker = marker_for_points(color, points)
    start_marker = f' marker-start="url(#{marker})"' if edge.get("bidirectional") else ""
    return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5"{dash_attr}{start_marker} marker-end="url(#{marker})"/>'


def draw_sequence_cross_edge(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    edge: dict,
    source_lane: int,
    target_lane: int,
    layout: dict[str, float],
) -> str:
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    color, dash = EDGE_STYLE.get(edge.get("kind", "cross_container"), EDGE_STYLE["cross_container"])
    if edge.get("kind") == "feedback":
        color, dash = EDGE_STYLE["feedback"]
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    if target_lane >= source_lane:
        x1, y1 = sx + sw, sy + sh / 2
        x2, y2 = tx, ty + th / 2
        channel_x = lane_gap_center(source_lane, layout) if target_lane == source_lane + 1 else (x1 + x2) / 2
    else:
        x1, y1 = sx, sy + sh / 2
        x2, y2 = tx + tw, ty + th / 2
        channel_x = lane_gap_center(target_lane, layout) if source_lane == target_lane + 1 else (x1 + x2) / 2
    if edge.get("kind") == "feedback" or target_lane < source_lane:
        y1 = clamp(y1 + (10 if edge.get("kind") == "feedback" else 12), sy + 10, sy + sh - 10)
        offset = 62 if edge.get("kind") == "feedback" else 34
        channel_y = min(LANE_Y + LANE_H - 24, max(sy + sh, ty + th) + offset)
        exit_offset = 6 if edge.get("kind") == "feedback" else 18
        exit_x = x1 - exit_offset if target_lane < source_lane else x1 + exit_offset
        points = points_to_svg(simplify_points([(x1, y1), (exit_x, y1), (exit_x, channel_y), (x2, channel_y), (x2, y2)]))
        marker = marker_for_points(color, points)
        return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5"{dash_attr} marker-end="url(#{marker})"/>'
    if abs(y1 - y2) <= 10:
        points = f"{x1},{y1} {x2},{y2}"
    else:
        points = points_to_svg(simplify_points([(x1, y1), (channel_x, y1), (channel_x, y2), (x2, y2)]))
    marker = marker_for_points(color, points)
    return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5"{dash_attr} marker-end="url(#{marker})"/>'


def bus_stub_y(
    source_x: float,
    channel_x: float,
    preferred_y: float,
    occupied_segments: list[tuple[tuple[float, float], tuple[float, float]]],
) -> float:
    y = preferred_y
    limit = BUS_Y - 10
    while y < limit:
        horizontal = ((source_x, y), (channel_x, y))
        if not any(orthogonal_segments_cross(horizontal[0], horizontal[1], seg[0], seg[1]) for seg in occupied_segments):
            return y
        y += 14
    return limit


def boundary_cross_module_points(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    source_lane: int,
    target_lane: int,
    layout: dict[str, float],
    edge: dict,
    cross_channel_allocator: dict[tuple[str, str], tuple[int, int]] | None = None,
) -> str:
    sx, sy, _sw, sh = source_box
    tx, ty, _tw, th = target_box
    direction = 1 if target_lane > source_lane else -1
    source_exit_x = lane_edge_x(source_lane, direction, layout)
    target_entry_x = lane_edge_x(target_lane, -direction, layout)
    source_y = clamp(sy + sh / 2, LANE_Y + 58, LANE_Y + LANE_H - 24)
    target_y = clamp(ty + th / 2, LANE_Y + 58, LANE_Y + LANE_H - 24)
    # Long cross-module edges are module interactions, not intra-module process
    # connectors. For adjacent lanes, draw only a short bridge in the gutter;
    # vertical node-to-node deltas would look like orphaned lane-side arrows.
    if abs(source_lane - target_lane) == 1:
        bridge_y = clamp((source_y + target_y) / 2, LANE_Y + 72, LANE_Y + LANE_H - 72)
        return points_to_svg([(source_exit_x, bridge_y), (target_entry_x, bridge_y)])
    channel_y = max(LANE_Y + LANE_H + 16, sy + sh + 16, ty + th + 16)
    return points_to_svg(simplify_points([
        (source_exit_x, source_y),
        (source_exit_x, channel_y),
        (target_entry_x, channel_y),
        (target_entry_x, target_y),
    ]))


def lane_edge_x(lane: int, direction: int, layout: dict[str, float]) -> float:
    return lane_x(lane, layout) + layout["lane_w"] if direction > 0 else lane_x(lane, layout)


def draw_swimlane_feedback_edge(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    edge: dict,
    source_lane: int,
    target_lane: int,
    layout: dict[str, float],
) -> str:
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    color, dash = EDGE_STYLE.get(edge.get("kind", "feedback"), EDGE_STYLE["feedback"])
    marker = marker_for_color(color)
    source_cy = sy + sh / 2
    target_cy = ty + th / 2
    if abs(source_cy - target_cy) <= 36 and abs(source_lane - target_lane) <= 1:
        if sx >= tx:
            x1, y1 = sx, source_cy
            x2, y2 = tx + tw, target_cy
        else:
            x1, y1 = sx + sw, source_cy
            x2, y2 = tx, target_cy
        points = center_port_cross_points(x1, y1, x2, y2)
        return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5" stroke-dasharray="{dash or "6 5"}" marker-end="url(#{marker})"/>'
    channel_y = BUS_Y + BUS_H + 12
    if source_lane >= target_lane:
        source_boundary = cross_boundary_x(source_lane, -1, layout)
        target_boundary = cross_boundary_x(target_lane, 1, layout)
        x1, y1 = sx, sy + sh / 2
        x2, y2 = tx, ty + th / 2
        target_stub_x = lane_x(target_lane, layout) + 18
    else:
        source_boundary = cross_boundary_x(source_lane, 1, layout)
        target_boundary = cross_boundary_x(target_lane, -1, layout)
        x1, y1 = sx + sw, sy + sh / 2
        x2, y2 = tx + tw, ty + th / 2
        target_stub_x = lane_x(target_lane, layout) + layout["lane_w"] - 18

    points = f"{x1},{y1} {x1},{channel_y} {source_boundary},{channel_y} {target_boundary},{channel_y} {target_stub_x},{channel_y} {target_stub_x},{y2} {x2},{y2}"
    marker = marker_for_points(color, points)
    return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5" stroke-dasharray="{dash or "6 5"}" marker-end="url(#{marker})"/>'


def lane_inner_channel(source_lane: int, target_lane: int, y: float, color: str, layout: dict[str, float]) -> str:
    if abs(source_lane - target_lane) <= 1:
        return ""
    left_lane = min(source_lane, target_lane)
    right_lane = max(source_lane, target_lane)
    parts: list[str] = []
    for lane in range(left_lane + 1, right_lane):
        x1 = lane_x(lane, layout)
        x2 = x1 + layout["lane_w"]
        parts.append(f'<polyline points="{x1},{y} {x2},{y}" fill="none" stroke="{color}" stroke-width="1.5"/>')
    return "".join(parts)


def lane_gap_channel(source_lane: int, target_lane: int, y: float, color: str, dash: str, layout: dict[str, float]) -> str:
    """Draw dashed cross-module segments only in the visible gaps between lanes."""
    if source_lane == target_lane:
        return ""
    dash_attr = f' stroke-dasharray="{dash or "6 5"}"'
    parts: list[str] = []
    left_lane = min(source_lane, target_lane)
    right_lane = max(source_lane, target_lane)
    for lane in range(left_lane, right_lane):
        x1 = lane_x(lane, layout) + layout["lane_w"]
        x2 = lane_x(lane + 1, layout)
        parts.append(f'<polyline points="{x1},{y} {x2},{y}" fill="none" stroke="{color}" stroke-width="1.5"{dash_attr}/>')
    return "".join(parts)


def quote_dot_id(value: str) -> str:
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


def draw_dfd_edge(
    edge: dict,
    pos: dict[str, tuple[float, float, float, float]],
    nodes: dict[str, dict],
    external_group_ids: set[str],
    vertical_external_ids: set[str] | None = None,
    container_boxes: dict[str, tuple[float, float, float, float]] | None = None,
    port_allocator: dict[tuple[str, str, str, str, str], tuple[int, int, float]] | None = None,
    channel_allocator: dict[tuple[str, str], float] | None = None,
    obstacle_boxes_by_container: dict[str, list[tuple[float, float, float, float]]] | None = None,
    occupied_segments_by_container: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] | None = None,
) -> str:
    vertical_external_ids = vertical_external_ids or set()
    container_boxes = container_boxes or {}
    source = nodes.get(edge.get("source"), {})
    target = nodes.get(edge.get("target"), {})
    source_container = source.get("container")
    target_container = target.get("container")
    if source_container in vertical_external_ids or target_container in vertical_external_ids:
        return draw_vertical_external_edge(
            pos[edge["source"]],
            pos[edge["target"]],
            short_edge_label(edge, 8),
            source_container in vertical_external_ids,
            container_boxes.get(source_container),
            container_boxes.get(target_container),
        )
    if source_container in external_group_ids or target_container in external_group_ids:
        return draw_external_module_boundary_edge(
            pos[edge["source"]],
            pos[edge["target"]],
            short_edge_label(edge, 8),
            source_container in external_group_ids,
            container_boxes.get(source_container),
            container_boxes.get(target_container),
        )
    if source_container == target_container:
        return draw_compound_internal_edge(
            pos[edge["source"]],
            pos[edge["target"]],
            edge,
            None,
            None,
            {},
            port_allocator or {},
            channel_allocator or {},
            (obstacle_boxes_by_container or {}).get(str(source_container), []),
            (occupied_segments_by_container or {}).get(str(source_container), []),
        )
    obstacle_boxes = (
        (obstacle_boxes_by_container or {}).get(str(source_container), [])
        + (obstacle_boxes_by_container or {}).get(str(target_container), [])
    )
    occupied_segments = (
        (occupied_segments_by_container or {}).get(str(source_container), [])
        + (occupied_segments_by_container or {}).get(str(target_container), [])
    )
    return draw_cross_module_edge_with_ports(pos[edge["source"]], pos[edge["target"]], sparse_edge_label(edge, 8), port_allocator or {}, obstacle_boxes, occupied_segments)


def draw_cross_module_edge_center_first(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    edge: dict,
) -> str:
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    color, dash = EDGE_STYLE.get(edge.get("kind", "cross_container"), EDGE_STYLE["cross_container"])
    marker = marker_for_color(color)
    dash_attr = f' stroke-dasharray="{dash or "6 5"}"'
    if tx >= sx:
        x1, y1 = sx + sw, sy + sh / 2
        x2, y2 = tx, ty + th / 2
    else:
        x1, y1 = sx, sy + sh / 2
        x2, y2 = tx + tw, ty + th / 2
    points = center_port_cross_points(x1, y1, x2, y2)
    return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5"{dash_attr} marker-end="url(#{marker})"/>'


def draw_external_group_edge(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    edge: dict,
    source_is_external_group: bool,
) -> str:
    color, dash = EDGE_STYLE.get(edge.get("kind", "cross_container"), EDGE_STYLE["cross_container"])
    marker = marker_for_color(color)
    dash_attr = f' stroke-dasharray="{dash or "6 5"}"'
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    if source_is_external_group:
        y1 = sy - 24 if sy > ty else sy
        if sy > ty:
            source_x = sx + sw / 2
            target_side = "left" if source_x <= tx + tw / 2 else "right"
            x2 = tx if target_side == "left" else tx + tw
            y2 = ty + th / 2
            channel_x = tx - 18 if target_side == "left" else tx + tw + 18
            points = points_to_svg(simplify_points([
                (source_x, y1),
                (channel_x, y1),
                (channel_x, y2),
                (x2, y2),
            ]))
            label_x = (source_x + channel_x) / 2
            label_y = min(y1 - 8, y2 + 22)
            label = edge_label_svg(str(edge.get("label")), label_x, label_y, color) if edge.get("label") else ""
            return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5"{dash_attr} marker-end="url(#{marker})"/>{label}'
        x = tx + tw / 2
        y2 = ty + th
        label_y = min(y1 - 8, y2 + 22)
    else:
        x = sx + sw / 2
        y1 = sy + sh
        y2 = ty
        label_y = max(y1 + 18, y2 - 8)
    label = edge_label_svg(str(edge.get("label")), x, label_y, color) if edge.get("label") else ""
    return f'<polyline points="{x},{y1} {x},{y2}" fill="none" stroke="{color}" stroke-width="1.5"{dash_attr} marker-end="url(#{marker})"/>{label}'


def draw_vertical_external_edge(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    edge: dict,
    source_is_external_group: bool,
    source_container_box: tuple[float, float, float, float] | None = None,
    target_container_box: tuple[float, float, float, float] | None = None,
) -> str:
    color, dash = EDGE_STYLE.get(edge.get("kind", "cross_container"), EDGE_STYLE["cross_container"])
    marker = marker_for_color(color)
    dash_attr = f' stroke-dasharray="{dash or "6 5"}"'
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    if source_is_external_group:
        ex, ey, ew, eh = source_container_box or source_box
        target_side = "left" if tx + tw / 2 >= ex + ew / 2 else "right"
        x1 = ex + ew if target_side == "left" else ex
        x2 = tx if target_side == "left" else tx + tw
        y = max(ey + 28, min(ty + th / 2, ey + eh - 28))
        points = f"{x1},{y} {x2},{y}"
    else:
        ex, ey, ew, eh = target_container_box or target_box
        source_side = "right" if ex + ew / 2 >= sx + sw / 2 else "left"
        x1 = sx + sw if source_side == "right" else sx
        x2 = ex if source_side == "right" else ex + ew
        y = max(ey + 28, min(sy + sh / 2, ey + eh - 28))
        points = f"{x1},{y} {x2},{y}"
    return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5"{dash_attr} marker-end="url(#{marker})"/>'


def draw_bottom_resource_edge(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    edge: dict,
) -> str:
    sx, sy, sw, _sh = source_box
    tx, ty, tw, th = target_box
    color, dash = EDGE_STYLE.get(edge.get("kind", "cross_container"), EDGE_STYLE["cross_container"])
    x = min(max(tx + tw / 2, sx + 60), sx + sw - 60)
    y1 = sy
    y2 = ty + th if ty + th < sy else ty
    dash_attr = f' stroke-dasharray="{dash or "6 5"}"'
    return f'<polyline points="{x},{y1} {x},{y2}" fill="none" stroke="{color}" stroke-width="1.5"{dash_attr}/>'


def draw_cross_module_edge(source_box: tuple[float, float, float, float], target_box: tuple[float, float, float, float], edge: dict) -> str:
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    color, dash = EDGE_STYLE.get(edge.get("kind", "cross_container"), EDGE_STYLE["cross_container"])
    marker = marker_for_color(color)
    x1, y1 = sx + sw, sy + sh / 2
    x2, y2 = tx, ty + th / 2
    if tx < sx:
        x1, y1 = sx, sy + sh / 2
        x2, y2 = tx + tw, ty + th / 2
    if ty + th < sy:
        y1 = sy
        y2 = ty + th
    elif ty > sy + sh:
        y1 = sy + sh
        y2 = ty
    elif sh > 180 and tx > sx:
        y1 = y2
    elif th > 180 and sx > tx:
        y2 = y1
    if abs(y2 - y1) < 18:
        y = (y1 + y2) / 2
        y1 = y2 = y
        points = f"{x1},{y1} {x2},{y2}"
    else:
        mid_x = (x1 + x2) / 2
        points = f"{x1},{y1} {mid_x},{y1} {mid_x},{y2} {x2},{y2}"
    if not dash:
        dash = "6 5"
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    label = ""
    if edge.get("label") and abs(x2 - x1) >= 120 and abs(y2 - y1) <= 20:
        label = edge_label_svg(str(edge.get("label")), (x1 + x2) / 2, y2 - 8, color)
    start_marker = f' marker-start="url(#{marker})"' if edge.get("bidirectional") else ""
    return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5"{dash_attr}{start_marker} marker-end="url(#{marker})"/>{label}'


def draw_cross_module_edge_with_ports(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    edge: dict,
    port_allocator: dict[tuple[str, str, str, str, str], tuple[int, int, float]],
    obstacle_boxes: list[tuple[float, float, float, float]] | None = None,
    occupied_segments: list[tuple[tuple[float, float], tuple[float, float]]] | None = None,
) -> str:
    source = str(edge.get("source"))
    target = str(edge.get("target"))
    color, dash = EDGE_STYLE.get(edge.get("kind", "cross_container"), EDGE_STYLE["cross_container"])
    points = simple_cross_module_points(source_box, target_box, source, target, port_allocator, occupied_segments or [])
    if not dash:
        dash = "6 5"
    dash_attr = f' stroke-dasharray="{dash}"'
    marker = marker_for_points(color, points)
    return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5"{dash_attr} marker-end="url(#{marker})"/>'


def simple_cross_module_points(
    source_box: tuple[float, float, float, float],
    target_box: tuple[float, float, float, float],
    source: str,
    target: str,
    port_allocator: dict[tuple[str, str, str, str, str], tuple[int, int, float]],
    occupied_segments: list[tuple[tuple[float, float], tuple[float, float]]] | None = None,
) -> str:
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    source_center = (sx + sw / 2, sy + sh / 2)
    target_center = (tx + tw / 2, ty + th / 2)
    if target_center[0] >= source_center[0]:
        source_side, target_side = "right", "left"
    else:
        source_side, target_side = "left", "right"
    center_x1, center_y1 = side_center_port(source_box, source_side)
    center_x2, center_y2 = side_center_port(target_box, target_side)
    if abs(center_y1 - center_y2) <= 36:
        return center_port_cross_points(center_x1, center_y1, center_x2, center_y2)
    source_count = port_bucket_count(source, source_side, "out", source, target, port_allocator)
    target_count = port_bucket_count(target, target_side, "in", source, target, port_allocator)
    source_allocated = allocated_port(source, source_box, source_side, "out", source, target, port_allocator)
    target_allocated = allocated_port(target, target_box, target_side, "in", source, target, port_allocator)
    source_candidates = candidate_ports_for_side(source_box, source_side, source_allocated, center_y2, source_count)
    target_candidates = candidate_ports_for_side(target_box, target_side, target_allocated, center_y1, target_count)
    best: list[tuple[float, float]] | None = None
    best_cost = float("inf")
    for source_port, source_bias in source_candidates:
        for target_port, target_bias in target_candidates:
            x1, y1 = source_port
            x2, y2 = target_port
            mid_x = (x1 + x2) / 2
            points = simplify_points([(x1, y1), (mid_x, y1), (mid_x, y2), (x2, y2)])
            cost = route_cost(points, source_box, target_box, [], occupied_segments or []) + source_bias + target_bias
            if abs(y1 - center_y1) < 1:
                cost -= 8
            if abs(y2 - center_y2) < 1:
                cost -= 8
            if cost < best_cost:
                best = points
                best_cost = cost
    assert best is not None
    return points_to_svg(best)


def side_center_port(box: tuple[float, float, float, float], side: str) -> tuple[float, float]:
    x, y, w, h = box
    if side == "top":
        return (x + w / 2, y)
    if side == "bottom":
        return (x + w / 2, y + h)
    if side == "left":
        return (x, y + h / 2)
    return (x + w, y + h / 2)


def marker_for_color(color: str, small: bool = True) -> str:
    marker = {
        "#168038": "arrow-green",
        "#E08100": "arrow-orange",
        "#B000B5": "arrow-purple",
        "#6F42C1": "arrow-purple",
        "#0B7285": "arrow-cyan",
    }.get(color, "arrow-blue")
    return f"{marker}-small" if small else marker


def marker_for_points(color: str, points: str) -> str:
    # Use one arrow size for the whole diagram. The renderer keeps the smaller
    # marker as the uniform default because the shortest local connector is what
    # makes oversized arrowheads visually noisy.
    _coords = parse_svg_points(points)
    return marker_for_color(color, small=True)


def parse_svg_points(points: str) -> list[tuple[float, float]]:
    coords: list[tuple[float, float]] = []
    for item in points.split():
        if "," not in item:
            continue
        raw_x, raw_y = item.split(",", 1)
        coords.append((float(raw_x), float(raw_y)))
    return coords


def polyline_segments_from_svg(svg: str) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    segments: list[tuple[tuple[float, float], tuple[float, float]]] = []
    for match in re.finditer(r'points="([^"]+)"', svg):
        points = parse_svg_points(match.group(1))
        for start, end in zip(points, points[1:]):
            if abs(start[0] - end[0]) < 0.5 or abs(start[1] - end[1]) < 0.5:
                segments.append((start, end))
    return segments


def polyline_length(points: list[tuple[float, float]]) -> float:
    total = 0.0
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        total += ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
    return total


def build_layout(lane_count: int) -> dict[str, float]:
    gap = LANE_GAP
    lane_w = (WIDTH - MARGIN * 2 - gap * (lane_count - 1)) / lane_count
    return {"lane_count": lane_count, "lane_gap": gap, "lane_w": lane_w}


def module_style_for_container(container: dict | None, index: int = 0) -> dict[str, str]:
    if container and container.get("kind") == "bus":
        return MODULE_STYLE["dark"]
    if container and container.get("kind") == "external_group":
        return MODULE_STYLE["purple"]
    color = str(container.get("color")) if container else ""
    if color in MODULE_STYLE and color != "dark":
        return MODULE_STYLE[color]
    palette = ["blue", "green", "orange", "purple"]
    return MODULE_STYLE[palette[index % len(palette)]]


def module_styles_by_container(containers: list[dict]) -> dict[str, dict[str, str]]:
    result: dict[str, dict[str, str]] = {}
    visual_index = 0
    for container in containers:
        container_id = str(container.get("id"))
        if not container_id:
            continue
        if container.get("kind") in {"bus", "external_group"}:
            result[container_id] = module_style_for_container(container, visual_index)
        else:
            palette = ["blue", "green", "orange", "purple"]
            result[container_id] = MODULE_STYLE[palette[visual_index % len(palette)]]
            visual_index += 1
    return result


def _edge_order(ir: dict) -> dict[str, int]:
    order: dict[str, int] = {}
    counter = 0
    for edge in ir.get("edges", []):
        for endpoint in [edge.get("source"), edge.get("target")]:
            if endpoint and endpoint not in order:
                order[endpoint] = counter
                counter += 1
    for node in ir.get("nodes", []):
        node_id = node.get("id")
        if node_id and node_id not in order:
            order[node_id] = counter
            counter += 1
    return order


def lane_x(index: int, layout: dict[str, float]) -> float:
    return MARGIN + index * (layout["lane_w"] + layout["lane_gap"])


def draw_node(node: dict, box: tuple[float, float, float, float], module_style: dict[str, str] | None = None) -> str:
    x, y, w, h = box
    if node.get("kind") == "bus":
        fill, stroke = NODE_STYLE["bus"]
    elif module_style:
        fill, stroke = module_style["card_fill"], module_style["card_stroke"]
    else:
        fill, stroke = NODE_STYLE.get(node.get("kind", "process"), NODE_STYLE["process"])
    if node.get("kind") == "data_store":
        return (
            f'<g><rect x="{x}" y="{y + 8}" width="{w}" height="{h - 16}" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>'
            f'<ellipse cx="{x + w / 2}" cy="{y + 8}" rx="{w / 2}" ry="8" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>'
            f'<ellipse cx="{x + w / 2}" cy="{y + h - 8}" rx="{w / 2}" ry="8" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>'
            f'{wrapped_text(node.get("label", ""), x + w / 2, y + h / 2, 12, max(4, int(w / 13)))}</g>'
        )
    return (
        f'<g><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>'
        f'{wrapped_text(node.get("label", ""), x + w / 2, y + h / 2, 12, max(4, int(w / 13)))}</g>'
    )


def draw_bus(ir: dict, pos: dict[str, tuple[float, float, float, float]]) -> str:
    bus_nodes = [node for node in ir.get("nodes", []) if node.get("kind") == "bus"]
    external_nodes = [node for node in ir.get("nodes", []) if node.get("kind") == "external"]
    bus_containers = [container for container in ir.get("containers", []) if container.get("kind") == "bus"]
    if not bus_nodes and not external_nodes and not bus_containers:
        return ""
    x = MARGIN
    w = WIDTH - MARGIN * 2
    bus_label = bus_nodes[0].get("label") if bus_nodes else (bus_containers[0].get("label") if bus_containers else "消息总线")
    parts = [
        f'<rect x="{x}" y="{BUS_Y}" width="{w}" height="{BUS_H}" rx="7" fill="#2F3E46" stroke="#2F3E46" stroke-width="2"/>',
        f'<text x="{WIDTH / 2}" y="{BUS_Y + 36}" text-anchor="middle" font-size="15" font-family="PingFang SC, Microsoft YaHei, sans-serif" font-weight="700" fill="#ffffff">{esc(bus_label)}</text>',
    ]
    for node in external_nodes:
        node_id = node.get("id")
        if node_id in pos:
            parts.append(draw_node(node, pos[node_id]))
    return "\n".join(parts)


def draw_edge(source_box: tuple[float, float, float, float], target_box: tuple[float, float, float, float], edge: dict) -> str:
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    color, dash = EDGE_STYLE.get(edge.get("kind", "flow"), EDGE_STYLE["flow"])
    marker = marker_for_color(color)
    x1, y1 = sx + sw, sy + sh / 2
    x2, y2 = tx, ty + th / 2
    if tx < sx:
        x1, y1 = sx, sy + sh / 2
        x2, y2 = tx + tw, ty + th / 2
    if abs((sx + sw / 2) - (tx + tw / 2)) < 14:
        cx = sx + sw / 2
        y1 = sy + sh
        y2 = ty
        points = f"{cx},{y1} {cx},{y2}"
        mid_x = cx
    elif abs((sy + sh / 2) - (ty + th / 2)) < 18:
        aligned_y = min(max((y1 + y2) / 2, max(sy + 10, ty + 10)), min(sy + sh - 10, ty + th - 10))
        y1 = y2 = aligned_y
        points = f"{x1},{y1} {x2},{y2}"
        mid_x = (x1 + x2) / 2
    else:
        mid_x = x1 + 14 if x2 >= x1 else x1 - 14
        points = f"{x1},{y1} {mid_x},{y1} {mid_x},{y2} {x2},{y2}"
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    label = ""
    if edge.get("label"):
        label_x, label_y = edge_label_anchor(x1, y1, mid_x, y2, x2, y2)
        label = edge_label_svg(str(edge.get("label")), label_x, label_y, color)
    return f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.5"{dash_attr} marker-end="url(#{marker})"/>{label}'


def edge_label_anchor(x1: float, y1: float, mid_x: float, y2: float, x2: float, _target_y: float) -> tuple[float, float]:
    """Place the label near the longest horizontal segment, slightly above the edge."""
    first_segment = abs(mid_x - x1)
    last_segment = abs(x2 - mid_x)
    if first_segment >= last_segment:
        return (x1 + mid_x) / 2, y1 - 8
    return (mid_x + x2) / 2, y2 - 8


def edge_label_svg(value: str, x: float, y: float, color: str) -> str:
    label = value if len(value) <= 14 else value[:13] + "…"
    width = max(32, len(label) * 8.2 + 16)
    height = 19
    rect_x = x - width / 2
    rect_y = y - height + 4
    return (
        f'<g><rect x="{rect_x}" y="{rect_y}" width="{width}" height="{height}" rx="4" '
        f'fill="#ffffff" fill-opacity="1" stroke="{color}" stroke-opacity="0.24" stroke-width="0.6"/>'
        f'<text x="{x}" y="{y}" text-anchor="middle" font-size="11" fill="{color}" '
        f'font-family="PingFang SC, Microsoft YaHei, sans-serif">{esc(label)}</text></g>'
    )


def text(value: str, x: float, y: float, size: int) -> str:
    return f'<text x="{x}" y="{y}" text-anchor="middle" font-size="{size}" font-family="PingFang SC, Microsoft YaHei, sans-serif" fill="#1F2933">{esc(value)}</text>'


def wrapped_text(value: str, x: float, y: float, size: int, max_chars: int) -> str:
    lines = wrap_label(value, max_chars)[:2]
    if not lines:
        lines = [""]
    start_y = y - (len(lines) - 1) * size * 0.58 + size * 0.35
    tspans = []
    for index, line in enumerate(lines):
        tspans.append(f'<tspan x="{x}" y="{start_y + index * size * 1.15}">{esc(line)}</tspan>')
    return (
        f'<text text-anchor="middle" font-size="{size}" '
        f'font-family="PingFang SC, Microsoft YaHei, sans-serif" fill="#1F2933">'
        f'{"".join(tspans)}</text>'
    )


def wrap_label(value: str, max_chars: int) -> list[str]:
    text_value = str(value or "")
    if len(text_value) <= max_chars:
        return [text_value]
    separators = ["/", "、", "，", ",", "和", "与", "及", "或", "->"]
    chunks = [text_value]
    for sep in separators:
        if sep in text_value:
            parts = [part for part in text_value.replace(sep, sep + "\n").split("\n") if part]
            chunks = parts
            break
    lines: list[str] = []
    current = ""
    for chunk in chunks:
        if len(current) + len(chunk) <= max_chars:
            current += chunk
        else:
            if current:
                lines.append(current)
            while len(chunk) > max_chars:
                lines.append(chunk[:max_chars])
                chunk = chunk[max_chars:]
            current = chunk
    if current:
        lines.append(current)
    if len(lines) > 2:
        lines = [lines[0], "".join(lines[1:])]
    if len(lines) == 2 and len(lines[1]) > max_chars:
        lines[1] = lines[1][: max(1, max_chars - 1)] + "…"
    return lines


def esc(value: str | None) -> str:
    return html.escape(str(value or ""), quote=True)


def safe_filename(value: str) -> str:
    safe = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in str(value or "diagram")).strip("_")
    return safe or "diagram"


if __name__ == "__main__":
    main()
