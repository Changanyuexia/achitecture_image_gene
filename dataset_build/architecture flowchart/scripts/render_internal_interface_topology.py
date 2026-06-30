#!/usr/bin/env python3
from __future__ import annotations

import argparse
import html
import json
import shutil
import subprocess
from pathlib import Path


WIDTH = 1100
HEIGHT = 620
FONT = "PingFang SC, Microsoft YaHei, sans-serif"
EXTERNAL_PANEL = (42, 58, 170, 500)
SYSTEM_PANEL = (250, 58, 790, 500)


def main() -> None:
    parser = argparse.ArgumentParser(description="Render black/white internal interface topology diagrams.")
    parser.add_argument("ir_path", type=Path)
    parser.add_argument("--out-dir", type=Path, default=Path("dataset_build/architecture flowchart/outputs/safety_check"))
    parser.add_argument("--run-name", default="internal_interface_topology")
    args = parser.parse_args()

    ir = json.loads(args.ir_path.read_text(encoding="utf-8"))
    run_dir = args.out_dir / args.run_name
    run_dir.mkdir(parents=True, exist_ok=True)
    output_name = safe_filename(ir.get("title") or Path(args.run_name).name)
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
    title = str(ir.get("title") or "")
    if "外部接口" in title or "外部接口" in str(ir.get("diagram_type") or ""):
        return render_external_interface(ir)
    if "内部接口" in title or "内部接口" in str(ir.get("diagram_type") or ""):
        docx_svg = render_docx_internal_interface(ir)
        if docx_svg:
            return docx_svg
    nodes = {node["id"]: node for node in ir.get("nodes", [])}
    compacted_edges = compact_edges(ir.get("edges", []))
    external_ids = {node_id for node_id, node in nodes.items() if node.get("kind") == "external"}
    side_id = select_side_sink(nodes, compacted_edges, external_ids)
    entry_id = select_entry(nodes, compacted_edges, external_ids, side_id)
    hub_id = select_hub(nodes, compacted_edges, external_ids, side_id, entry_id)
    edges = reduce_transitive_edges(compacted_edges)
    pos = layout_nodes(nodes, compacted_edges, external_ids, side_id, entry_id, hub_id)

    parts = [
        svg_header(ir.get("title") or "内部接口通信拓扑示意图"),
        panel("外部环境", EXTERNAL_PANEL, 20),
        panel(str(ir.get("system_label") or "系统边界"), SYSTEM_PANEL, 22),
    ]

    occupied: list[tuple[tuple[float, float], tuple[float, float]]] = []
    fanin_edges = hub_fanin_edges(edges, pos, hub_id, side_id)
    fanin_pairs = {(edge.get("source"), edge.get("target")) for edge in fanin_edges}
    fanout_groups = source_fanout_groups(edges, pos, hidden_targets={side_id, hub_id})
    fanout_pairs = {(edge.get("source"), edge.get("target")) for group in fanout_groups for edge in group}
    if fanin_edges:
        parts.append(draw_hub_fanin(fanin_edges, pos, str(hub_id), occupied))
    for group in fanout_groups:
        parts.append(draw_source_fanout(group, pos, occupied))
    for edge in edges:
        if (edge.get("source"), edge.get("target")) in fanin_pairs:
            continue
        if (edge.get("source"), edge.get("target")) in fanout_pairs:
            continue
        if edge.get("source") in pos and edge.get("target") in pos and edge.get("target") != side_id:
            parts.append(draw_edge(edge, pos, occupied))
    if side_id:
        parts.append(draw_side_bus(edges, pos, side_id, occupied, hidden_sources={str(edge.get("source")) for edge in fanin_edges}))
    for node_id, node in nodes.items():
        if node_id in pos:
            parts.append(node_box(node.get("label", ""), pos[node_id], tall=node_id == side_id))
    parts.append("</svg>")
    return "\n".join(part for part in parts if part) + "\n"


def render_external_interface(ir: dict) -> str:
    nodes = {node["id"]: node for node in ir.get("nodes", [])}
    external_ids = [node_id for node_id, node in nodes.items() if node.get("kind") == "external" or "外部" in str(node.get("label", ""))]
    external_id = external_ids[0] if external_ids else next(iter(nodes), "")
    data_module_id = _find_node(nodes, ["数据抽取", "转换"]) or _highest_degree_node(nodes, ir.get("edges", []), exclude={external_id})
    iface_ids = [
        node_id
        for node_id, node in nodes.items()
        if node_id not in {external_id, data_module_id}
    ]
    iface_ids = sorted(iface_ids, key=lambda node_id: (0 if "文件" in nodes[node_id].get("label", "") else 1, nodes[node_id].get("label", "")))
    title = str(ir.get("title") or "图17 外部接口通信拓扑示意图")
    parts = [
        svg_header(title),
        panel("外部环境", EXTERNAL_PANEL, 24),
        panel("体系能力评估系统", SYSTEM_PANEL, 24),
    ]
    external_box = (72, 220, 116, 120)
    module_box = (430, 132, 390, 310)
    parts.append(node_box(nodes.get(external_id, {}).get("label", "外部环境"), external_box, tall=False))
    parts.append(
        f'<rect x="{module_box[0]}" y="{module_box[1]}" width="{module_box[2]}" height="{module_box[3]}" '
        'fill="#ffffff" stroke="#111111" stroke-width="2"/>'
        f'<text x="{module_box[0] + module_box[2] / 2}" y="{module_box[1] + 34}" text-anchor="middle" '
        f'font-size="24" font-family="{FONT}" fill="#111111">{esc(nodes.get(data_module_id, {}).get("label", "数据抽取转换"))}</text>'
    )
    iface_boxes: dict[str, tuple[float, float, float, float]] = {}
    for index, node_id in enumerate(iface_ids[:3]):
        iface_boxes[node_id] = (486, 194 + index * 124, 288, 82)
        parts.append(node_box(nodes[node_id].get("label", ""), iface_boxes[node_id], tall=False))
    trunk_x = 316
    source_port = (external_box[0] + external_box[2], external_box[1] + external_box[3] / 2)
    parts.append(polyline([source_port, (trunk_x, source_port[1])], marker=False))
    for node_id, box in iface_boxes.items():
        target_port = (box[0], box[1] + box[3] / 2)
        parts.append(polyline([(trunk_x, source_port[1]), (trunk_x, target_port[1]), target_port], marker=True))
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def render_docx_internal_interface(ir: dict) -> str:
    nodes = {node["id"]: node for node in ir.get("nodes", [])}
    role = {
        "external": _find_node(nodes, ["外部"]),
        "entry": _find_node(nodes, ["数据抽取"]),
        "indicator": _find_node(nodes, ["指标"]),
        "model": _find_node(nodes, ["评估模型"]),
        "plan": _find_node(nodes, ["评估方案"]),
        "resource": _find_node(nodes, ["资源管理"]),
        "analysis": _find_node(nodes, ["结果分析"]),
        "report": _find_node(nodes, ["报告"]),
    }
    if any(value is None for value in role.values()):
        return ""
    title = str(ir.get("title") or "图18 内部接口通信拓扑示意图")
    pos = {
        role["external"]: (74, 212, 112, 74),
        role["entry"]: (300, 146, 176, 74),
        role["indicator"]: (562, 146, 182, 74),
        role["model"]: (784, 146, 170, 74),
        role["plan"]: (562, 292, 176, 74),
        role["analysis"]: (300, 438, 176, 74),
        role["report"]: (562, 438, 176, 74),
        role["resource"]: (924, 284, 88, 234),
    }
    parts = [
        svg_header(title),
        panel("外部环境", EXTERNAL_PANEL, 20),
        panel("系统边界", SYSTEM_PANEL, 22),
    ]
    route_by_pair = {
        (role["external"], role["entry"]): [(186, 249), (242, 249), (242, 183), (300, 183)],
        (role["entry"], role["indicator"]): [(476, 183), (562, 183)],
        (role["entry"], role["model"]): [(476, 183), (514, 183), (514, 112), (784, 112), (784, 183)],
        (role["entry"], role["plan"]): [(388, 220), (388, 328), (562, 328)],
        (role["indicator"], role["plan"]): [(653, 220), (653, 292)],
        (role["model"], role["plan"]): [(869, 220), (869, 258), (650, 258), (650, 292)],
        (role["plan"], role["analysis"]): [(650, 366), (650, 402), (388, 402), (388, 438)],
        (role["analysis"], role["report"]): [(476, 475), (562, 475)],
        (role["indicator"], role["resource"]): [(744, 183), (892, 183), (892, 356), (924, 356)],
        (role["model"], role["resource"]): [(954, 183), (992, 183), (992, 328), (924, 328)],
        (role["plan"], role["resource"]): [(738, 329), (892, 329), (892, 402), (924, 402)],
        (role["report"], role["resource"]): [(738, 475), (892, 475), (892, 446), (924, 446)],
    }
    for edge in compact_edges(ir.get("edges", [])):
        source = str(edge.get("source") or "")
        target = str(edge.get("target") or "")
        points = route_by_pair.get((source, target))
        if points:
            parts.append(polyline(points, label=edge_label(edge), marker=True, bidirectional=bool(edge.get("bidirectional"))))
    for node_id, box in pos.items():
        parts.append(node_box(nodes[node_id].get("label", ""), box, tall=node_id == role["resource"]))
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def compact_edges(edges: list[dict]) -> list[dict]:
    result: dict[tuple[str, str], dict] = {}
    for edge in edges:
        source = str(edge.get("source") or "")
        target = str(edge.get("target") or "")
        if not source or not target or source == target:
            continue
        reverse = (target, source)
        if reverse in result:
            result[reverse]["bidirectional"] = True
            continue
        key = (source, target)
        if key not in result:
            result[key] = dict(edge)
    return list(result.values())


def reduce_transitive_edges(edges: list[dict]) -> list[dict]:
    result: list[dict] = []
    for edge in edges:
        source = str(edge.get("source") or "")
        target = str(edge.get("target") or "")
        if has_alternative_path(source, target, edges, skip=edge):
            continue
        result.append(edge)
    return result


def has_alternative_path(source: str, target: str, edges: list[dict], skip: dict) -> bool:
    graph: dict[str, list[str]] = {}
    for edge in edges:
        if edge is skip:
            continue
        graph.setdefault(str(edge.get("source") or ""), []).append(str(edge.get("target") or ""))
    frontier = list(graph.get(source, []))
    seen = {source}
    while frontier:
        node_id = frontier.pop(0)
        if node_id == target:
            return True
        if node_id in seen:
            continue
        seen.add(node_id)
        frontier.extend(graph.get(node_id, []))
    return False


def select_side_sink(nodes: dict[str, dict], edges: list[dict], external_ids: set[str]) -> str | None:
    indeg, outdeg = degrees(nodes, edges)
    candidates = [
        node_id
        for node_id in nodes
        if node_id not in external_ids and indeg[node_id] >= 2 and outdeg[node_id] <= 1
    ]
    return max(candidates, key=lambda node_id: (indeg[node_id], -outdeg[node_id], node_id), default=None)


def select_entry(nodes: dict[str, dict], edges: list[dict], external_ids: set[str], side_id: str | None) -> str | None:
    targets = [edge.get("target") for edge in edges if edge.get("source") in external_ids and edge.get("target") != side_id]
    if targets:
        return str(targets[0])
    indeg, outdeg = degrees(nodes, edges)
    candidates = [node_id for node_id in nodes if node_id not in external_ids and node_id != side_id and indeg[node_id] == 0]
    return max(candidates, key=lambda node_id: (outdeg[node_id], node_id), default=None)


def select_hub(
    nodes: dict[str, dict],
    edges: list[dict],
    external_ids: set[str],
    side_id: str | None,
    entry_id: str | None,
) -> str | None:
    indeg, outdeg = degrees(nodes, edges, ignored_targets={side_id} if side_id else set())
    candidates = [node_id for node_id in nodes if node_id not in external_ids and node_id not in {side_id, entry_id}]
    return max(candidates, key=lambda node_id: (indeg[node_id], outdeg[node_id], node_id), default=None)


def degrees(nodes: dict[str, dict], edges: list[dict], ignored_targets: set[str] | None = None) -> tuple[dict[str, int], dict[str, int]]:
    ignored_targets = ignored_targets or set()
    indeg = {node_id: 0 for node_id in nodes}
    outdeg = {node_id: 0 for node_id in nodes}
    for edge in edges:
        source = str(edge.get("source") or "")
        target = str(edge.get("target") or "")
        if source not in nodes or target not in nodes or target in ignored_targets:
            continue
        outdeg[source] += 1
        indeg[target] += 1
    return indeg, outdeg


def layout_nodes(
    nodes: dict[str, dict],
    edges: list[dict],
    external_ids: set[str],
    side_id: str | None,
    entry_id: str | None,
    hub_id: str | None,
) -> dict[str, tuple[float, float, float, float]]:
    pos: dict[str, tuple[float, float, float, float]] = {}
    for index, node_id in enumerate(sorted(external_ids)):
        pos[node_id] = (74, 212 + index * 90, 112, 74)
    if side_id:
        pos[side_id] = (925, 286, 88, 230)
    if entry_id:
        pos[entry_id] = (298, 145, 170, 72)
    if hub_id:
        pos[hub_id] = (562, 292, 170, 72)

    preds, succs = adjacency(nodes, edges, ignored={side_id} if side_id else set())
    upstream = [
        node_id
        for node_id in preds.get(hub_id or "", [])
        if node_id not in {entry_id, hub_id, side_id} and node_id not in external_ids
    ]
    upstream = sorted(upstream, key=lambda node_id: (len(preds[node_id]), node_id))
    top_slots = [(520, 145), (742, 145), (625, 225)]
    for node_id, (x, y) in zip(upstream, top_slots):
        pos[node_id] = (x, y, 150, 72)

    bottom_chain = downstream_chain(hub_id, succs, side_id)
    bottom_slots = [(298, 438), (742, 438), (520, 438)]
    for node_id, (x, y) in zip(bottom_chain, bottom_slots):
        if node_id not in pos:
            pos[node_id] = (x, y, 150, 72)

    remaining = [
        node_id
        for node_id in nodes
        if node_id not in pos and node_id not in external_ids and node_id != side_id
    ]
    fallback_slots = [(742, 292), (298, 292), (520, 225), (742, 225), (470, 330)]
    for node_id, (x, y) in zip(sorted(remaining), fallback_slots):
        pos[node_id] = (x, y, 150, 72)
    return pos


def adjacency(nodes: dict[str, dict], edges: list[dict], ignored: set[str]) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    preds = {node_id: [] for node_id in nodes}
    succs = {node_id: [] for node_id in nodes}
    for edge in edges:
        source = str(edge.get("source") or "")
        target = str(edge.get("target") or "")
        if source in nodes and target in nodes and target not in ignored:
            preds[target].append(source)
            succs[source].append(target)
    return preds, succs


def downstream_chain(start_id: str | None, succs: dict[str, list[str]], side_id: str | None) -> list[str]:
    chain: list[str] = []
    seen: set[str] = set()
    cursor = start_id
    while cursor:
        candidates = [node_id for node_id in succs.get(cursor, []) if node_id != side_id and node_id not in seen]
        if not candidates:
            break
        next_id = min(candidates, key=lambda node_id: (len([item for item in succs.get(node_id, []) if item != side_id]) == 0, node_id))
        chain.append(next_id)
        seen.add(next_id)
        cursor = next_id
    return chain


def hub_fanin_edges(
    edges: list[dict],
    pos: dict[str, tuple[float, float, float, float]],
    hub_id: str | None,
    side_id: str | None,
) -> list[dict]:
    if not hub_id or hub_id not in pos:
        return []
    _hx, hy, _hw, _hh = pos[hub_id]
    incoming = [
        edge
        for edge in edges
        if edge.get("target") == hub_id
        and edge.get("source") in pos
        and edge.get("source") != side_id
        and pos[str(edge.get("source"))][1] < hy
    ]
    return incoming if len(incoming) >= 2 else []


def draw_hub_fanin(
    edges: list[dict],
    pos: dict[str, tuple[float, float, float, float]],
    hub_id: str,
    occupied: list[tuple[tuple[float, float], tuple[float, float]]],
) -> str:
    hx, hy, hw, _hh = pos[hub_id]
    hub_top = (hx + hw / 2, hy)
    bus_y = hy - 34
    sources = sorted([str(edge.get("source")) for edge in edges], key=lambda node_id: center(pos[node_id])[0])
    source_ports: list[float] = []
    parts: list[str] = []
    for index, source in enumerate(sources):
        sx, sy, sw, sh = pos[source]
        exit_x = sx + sw / 2
        if abs(exit_x - hub_top[0]) < 18:
            exit_x += (index - (len(sources) - 1) / 2) * 24
            exit_x = clamp(exit_x, sx + 24, sx + sw - 24)
        source_ports.append(exit_x)
        parts.append(polyline_reserve([(exit_x, sy + sh), (exit_x, bus_y)], occupied, marker=False))
    if source_ports:
        parts.append(polyline_reserve([(min(source_ports), bus_y), (max(source_ports), bus_y)], occupied, marker=False))
        parts.append(polyline_reserve([(hub_top[0], bus_y), hub_top], occupied, marker=True))
    return "\n".join(parts)


def source_fanout_groups(
    edges: list[dict],
    pos: dict[str, tuple[float, float, float, float]],
    hidden_targets: set[str | None],
) -> list[list[dict]]:
    by_source: dict[str, list[dict]] = {}
    for edge in edges:
        source = str(edge.get("source") or "")
        target = str(edge.get("target") or "")
        if source not in pos or target not in pos or target in hidden_targets:
            continue
        sx, sy, sw, sh = pos[source]
        tx, ty, tw, th = pos[target]
        if tx <= sx + sw:
            continue
        if abs((sy + sh / 2) - (ty + th / 2)) > max(sh, th) * 0.75:
            continue
        by_source.setdefault(source, []).append(edge)
    return [group for group in by_source.values() if len(group) >= 2]


def draw_source_fanout(
    edges: list[dict],
    pos: dict[str, tuple[float, float, float, float]],
    occupied: list[tuple[tuple[float, float], tuple[float, float]]],
) -> str:
    source = str(edges[0].get("source") or "")
    sx, sy, sw, sh = pos[source]
    source_port = (sx + sw, sy + sh / 2)
    targets = sorted([str(edge.get("target")) for edge in edges], key=lambda node_id: pos[node_id][0])
    branch_x = source_port[0] + 24
    parts = [polyline_reserve([source_port, (branch_x, source_port[1])], occupied, marker=False)]
    for index, target in enumerate(targets):
        tx, ty, tw, th = pos[target]
        target_port = (tx, ty + th / 2)
        if index == 0 and not horizontal_hits_node(branch_x, tx, source_port[1], pos, {source, target}):
            parts.append(polyline_reserve([(branch_x, source_port[1]), target_port], occupied, marker=True))
            continue
        channel_y = min(sy, ty) - 28 - index * 8
        channel_x = tx - 40
        parts.append(polyline_reserve([
            (branch_x, source_port[1]),
            (branch_x, channel_y),
            (channel_x, channel_y),
            (channel_x, target_port[1]),
            target_port,
        ], occupied, marker=True))
    return "\n".join(parts)


def draw_edge(
    edge: dict,
    pos: dict[str, tuple[float, float, float, float]],
    occupied: list[tuple[tuple[float, float], tuple[float, float]]],
) -> str:
    source = str(edge.get("source") or "")
    target = str(edge.get("target") or "")
    points = route_between_boxes(source, target, pos, occupied)
    return polyline_reserve(points, occupied, label=edge_label(edge), bidirectional=bool(edge.get("bidirectional")))


def draw_side_bus(
    edges: list[dict],
    pos: dict[str, tuple[float, float, float, float]],
    side_id: str,
    occupied: list[tuple[tuple[float, float], tuple[float, float]]],
    hidden_sources: set[str] | None = None,
) -> str:
    hidden_sources = hidden_sources or set()
    incoming = [
        edge
        for edge in edges
        if edge.get("target") == side_id
        and edge.get("source") in pos
        and str(edge.get("source")) not in hidden_sources
    ]
    if not incoming:
        return ""
    sx, sy, sw, sh = pos[side_id]
    bus_x = sx - 36
    incoming = sorted(incoming, key=lambda edge: center(pos[str(edge.get("source"))])[1])
    parts: list[str] = []
    bus_ys: list[float] = []
    for index, edge in enumerate(incoming):
        source = str(edge.get("source"))
        bx, by, bw, bh = pos[source]
        start = (bx + bw, by + bh / 2)
        if horizontal_hits_node(start[0], bus_x, start[1], pos, {source, side_id}):
            channel_x = bx + bw + 24
            route_y = by - 16 if by < 260 else by + bh + 34 + index * 4
            parts.append(polyline_reserve([start, (channel_x, start[1]), (channel_x, route_y), (bus_x, route_y)], occupied, marker=False))
        else:
            route_y = start[1]
            parts.append(polyline_reserve([start, (bus_x, route_y)], occupied, marker=False))
        bus_ys.append(route_y)
    if bus_ys:
        target_y = sy + sh / 2
        parts.append(polyline_reserve([(bus_x, min(bus_ys + [target_y])), (bus_x, max(bus_ys + [target_y]))], occupied, marker=False))
        target_y = sy + sh / 2
        parts.append(polyline_reserve([(bus_x, target_y), (sx, target_y)], occupied, marker=True))
    return "\n".join(parts)


def route_between_boxes(
    source_id: str,
    target_id: str,
    pos: dict[str, tuple[float, float, float, float]],
    occupied: list[tuple[tuple[float, float], tuple[float, float]]],
) -> list[tuple[float, float]]:
    source = pos[source_id]
    target = pos[target_id]
    sx, sy, sw, sh = source
    tx, ty, tw, th = target
    scx, scy = center(source)
    tcx, tcy = center(target)
    clearance = 28
    candidates: list[list[tuple[float, float]]] = []

    if sy + sh <= ty and abs(scx - tcx) < max(sw, tw) * 1.8:
        exit_x = clamp(scx, sx + 24, sx + sw - 24)
        target_x = clamp(exit_x, tx + 24, tx + tw - 24)
        candidates.append([(exit_x, sy + sh), (target_x, ty)])
        mid_y = (sy + sh + ty) / 2
        candidates.append([(exit_x, sy + sh), (exit_x, mid_y), (target_x, mid_y), (target_x, ty)])
    elif ty + th <= sy and abs(scx - tcx) < max(sw, tw) * 1.8:
        exit_x = clamp(scx, sx + 24, sx + sw - 24)
        target_x = clamp(exit_x, tx + 24, tx + tw - 24)
        candidates.append([(exit_x, sy), (target_x, ty + th)])
        mid_y = (ty + th + sy) / 2
        candidates.append([(exit_x, sy), (exit_x, mid_y), (target_x, mid_y), (target_x, ty + th)])
    elif sx + sw <= tx:
        candidates.append([(sx + sw, scy), (tx, tcy)])
        mid_x = (sx + sw + tx) / 2
        candidates.append([(sx + sw, scy), (mid_x, scy), (mid_x, tcy), (tx, tcy)])
        top_y = min(sy, ty) - clearance
        bottom_y = max(sy + sh, ty + th) + clearance
        candidates.append([(sx + sw, scy), (sx + sw, top_y), (tx, top_y), (tx, tcy)])
        candidates.append([(sx + sw, scy), (sx + sw, bottom_y), (tx, bottom_y), (tx, tcy)])
    elif tx + tw <= sx:
        candidates.append([(sx, scy), (tx + tw, tcy)])
        mid_x = (tx + tw + sx) / 2
        candidates.append([(sx, scy), (mid_x, scy), (mid_x, tcy), (tx + tw, tcy)])
        bottom_y = max(sy + sh, ty + th) + clearance
        candidates.append([(sx, scy), (sx, bottom_y), (tx + tw, bottom_y), (tx + tw, tcy)])
    if not candidates:
        candidates.append([(sx + sw, scy), (tx, tcy)])
    obstacles = {node_id: box for node_id, box in pos.items() if node_id not in {source_id, target_id}}
    return min(candidates, key=lambda points: route_cost(points, obstacles, occupied))


def route_cost(
    points: list[tuple[float, float]],
    obstacles: dict[str, tuple[float, float, float, float]],
    occupied: list[tuple[tuple[float, float], tuple[float, float]]],
) -> float:
    points = simplify(points)
    cost = path_length(points) * 0.02 + max(0, len(points) - 2) * 6
    for a, b in segments(points):
        if a[0] != b[0] and a[1] != b[1]:
            cost += 10000
        for box in obstacles.values():
            if segment_hits_rect(a, b, expand_box(box, 5)):
                cost += 10000
            elif segment_hits_rect(a, b, expand_box(box, 14)):
                cost += 300
        for occupied_a, occupied_b in occupied:
            if same_axis_overlap(a, b, occupied_a, occupied_b) > 1:
                cost += 500 + same_axis_overlap(a, b, occupied_a, occupied_b) * 3
            elif orthogonal_cross(a, b, occupied_a, occupied_b):
                cost += 120
    return cost


def path_length(points: list[tuple[float, float]]) -> float:
    return sum(abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in segments(points))


def segments(points: list[tuple[float, float]]) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    return list(zip(points, points[1:]))


def reserve_segments(points: list[tuple[float, float]], occupied: list[tuple[tuple[float, float], tuple[float, float]]]) -> None:
    occupied.extend(segments(simplify(points)))


def segment_hits_rect(a: tuple[float, float], b: tuple[float, float], box: tuple[float, float, float, float]) -> bool:
    x, y, w, h = box
    if a[0] == b[0]:
        sx = a[0]
        y1, y2 = sorted((a[1], b[1]))
        return x <= sx <= x + w and y1 < y + h and y2 > y
    if a[1] == b[1]:
        sy = a[1]
        x1, x2 = sorted((a[0], b[0]))
        return y <= sy <= y + h and x1 < x + w and x2 > x
    return True


def expand_box(box: tuple[float, float, float, float], pad: float) -> tuple[float, float, float, float]:
    x, y, w, h = box
    return x - pad, y - pad, w + 2 * pad, h + 2 * pad


def same_axis_overlap(
    a1: tuple[float, float],
    a2: tuple[float, float],
    b1: tuple[float, float],
    b2: tuple[float, float],
) -> float:
    if a1[1] == a2[1] == b1[1] == b2[1]:
        a_min, a_max = sorted((a1[0], a2[0]))
        b_min, b_max = sorted((b1[0], b2[0]))
        return max(0, min(a_max, b_max) - max(a_min, b_min))
    if a1[0] == a2[0] == b1[0] == b2[0]:
        a_min, a_max = sorted((a1[1], a2[1]))
        b_min, b_max = sorted((b1[1], b2[1]))
        return max(0, min(a_max, b_max) - max(a_min, b_min))
    return 0


def orthogonal_cross(
    a1: tuple[float, float],
    a2: tuple[float, float],
    b1: tuple[float, float],
    b2: tuple[float, float],
) -> bool:
    if a1[1] == a2[1] and b1[0] == b2[0]:
        ax1, ax2 = sorted((a1[0], a2[0]))
        by1, by2 = sorted((b1[1], b2[1]))
        return ax1 < b1[0] < ax2 and by1 < a1[1] < by2
    if a1[0] == a2[0] and b1[1] == b2[1]:
        ay1, ay2 = sorted((a1[1], a2[1]))
        bx1, bx2 = sorted((b1[0], b2[0]))
        return ay1 < b1[1] < ay2 and bx1 < a1[0] < bx2
    return False


def horizontal_hits_node(
    x1: float,
    x2: float,
    y: float,
    pos: dict[str, tuple[float, float, float, float]],
    ignored: set[str],
) -> bool:
    left, right = sorted((x1, x2))
    for node_id, (x, ny, w, h) in pos.items():
        if node_id in ignored:
            continue
        if x < right and x + w > left and ny - 4 <= y <= ny + h + 4:
            return True
    return False


def center(box: tuple[float, float, float, float]) -> tuple[float, float]:
    x, y, w, h = box
    return x + w / 2, y + h / 2


def clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def svg_header(title: str) -> str:
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}">',
        "<defs>",
        '<marker id="arrow-black" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L0,6 L7,3 z" fill="#111111"/></marker>',
        "</defs>",
        '<rect x="0" y="0" width="100%" height="100%" fill="#ffffff"/>',
        f'<text x="{WIDTH / 2}" y="34" text-anchor="middle" font-size="24" font-weight="700" font-family="{FONT}" fill="#111111">{esc(title)}</text>',
    ])


def panel(label: str, box: tuple[float, float, float, float], title_size: int) -> str:
    x, y, w, h = box
    return "\n".join([
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#ffffff" stroke="#111111" stroke-width="2"/>',
        f'<text x="{x + w / 2}" y="{y + 42}" text-anchor="middle" font-size="{title_size}" font-family="{FONT}" fill="#111111">{esc(label)}</text>',
    ])


def node_box(label: str, box: tuple[float, float, float, float], tall: bool = False) -> str:
    x, y, w, h = box
    font_size = 18 if tall else 19
    max_chars = 4 if tall else 7
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#ffffff" stroke="#111111" stroke-width="2"/>'
        f'{wrapped_text(label, x + w / 2, y + h / 2, font_size, max_chars)}'
    )


def wrapped_text(label: str, cx: float, cy: float, font_size: int, max_chars: int) -> str:
    text = str(label or "")
    lines = [text[i:i + max_chars] for i in range(0, len(text), max_chars)] or [""]
    if len(lines) > 3:
        lines = lines[:2] + [lines[2][: max(1, max_chars - 1)] + "…"]
    start = cy - (len(lines) - 1) * font_size * 0.62
    return "".join(
        f'<text x="{cx}" y="{start + index * font_size * 1.24}" text-anchor="middle" dominant-baseline="middle" '
        f'font-size="{font_size}" font-family="{FONT}" fill="#111111">{esc(line)}</text>'
        for index, line in enumerate(lines)
    )


def polyline(
    points: list[tuple[float, float]],
    label: str = "",
    marker: bool = True,
    bidirectional: bool = False,
) -> str:
    points = simplify(points)
    point_text = " ".join(f"{round(x, 1)},{round(y, 1)}" for x, y in points)
    marker_end = ' marker-end="url(#arrow-black)"' if marker else ""
    marker_start = ' marker-start="url(#arrow-black)"' if bidirectional else ""
    label_svg = ""
    if label and len(points) >= 2:
        x1, y1 = points[0]
        x2, _y2 = points[1]
        label_svg = edge_label_svg(label, (x1 + x2) / 2, y1 - 7)
    return f'<polyline points="{point_text}" fill="none" stroke="#111111" stroke-width="1.8"{marker_start}{marker_end}/>{label_svg}'


def polyline_reserve(
    points: list[tuple[float, float]],
    occupied: list[tuple[tuple[float, float], tuple[float, float]]],
    label: str = "",
    marker: bool = True,
    bidirectional: bool = False,
) -> str:
    clean = shorten_arrow_endpoint(simplify(points)) if marker else simplify(points)
    reserve_segments(clean, occupied)
    return polyline(clean, label=label, marker=marker, bidirectional=bidirectional)


def shorten_arrow_endpoint(points: list[tuple[float, float]], amount: float = 5) -> list[tuple[float, float]]:
    if len(points) < 2:
        return points
    result = list(points)
    prev_x, prev_y = result[-2]
    end_x, end_y = result[-1]
    if abs(prev_x - end_x) < 1e-6:
        direction = 1 if end_y > prev_y else -1
        result[-1] = (end_x, end_y - direction * amount)
    elif abs(prev_y - end_y) < 1e-6:
        direction = 1 if end_x > prev_x else -1
        result[-1] = (end_x - direction * amount, end_y)
    return result


def simplify(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    if len(points) <= 2:
        return points
    result = [points[0]]
    for point in points[1:]:
        if point != result[-1]:
            result.append(point)
    changed = True
    while changed:
        changed = False
        clean = [result[0]]
        for index in range(1, len(result) - 1):
            ax, ay = clean[-1]
            bx, by = result[index]
            cx, cy = result[index + 1]
            if (ax == bx == cx) or (ay == by == cy):
                changed = True
                continue
            clean.append((bx, by))
        clean.append(result[-1])
        result = clean
    return result


def edge_label(edge: dict) -> str:
    return ""


def edge_label_svg(label: str, x: float, y: float) -> str:
    width = max(34, len(label) * 11 + 10)
    return (
        f'<rect x="{x - width / 2}" y="{y - 17}" width="{width}" height="20" fill="#ffffff"/>'
        f'<text x="{x}" y="{y}" text-anchor="middle" font-size="13" font-family="{FONT}" fill="#111111">{esc(label)}</text>'
    )


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _find_node(nodes: dict[str, dict], keywords: list[str]) -> str | None:
    for node_id, node in nodes.items():
        label = str(node.get("label", ""))
        if all(keyword in label for keyword in keywords):
            return node_id
    return None


def _highest_degree_node(nodes: dict[str, dict], edges: list[dict], exclude: set[str] | None = None) -> str:
    exclude = exclude or set()
    degree = {node_id: 0 for node_id in nodes if node_id not in exclude}
    for edge in edges:
        source = str(edge.get("source") or "")
        target = str(edge.get("target") or "")
        if source in degree:
            degree[source] += 1
        if target in degree:
            degree[target] += 1
    return max(degree, key=lambda node_id: (degree[node_id], node_id), default=next(iter(nodes), ""))


def safe_filename(value: object) -> str:
    text = str(value or "diagram").strip()
    keep = []
    for ch in text:
        if ch.isalnum() or ch in "-_（）() 图示意拓扑通信接口内外部":
            keep.append(ch)
        elif ch.isspace():
            keep.append("_")
    safe = "".join(keep).strip("_")
    return safe or "diagram"


if __name__ == "__main__":
    main()
