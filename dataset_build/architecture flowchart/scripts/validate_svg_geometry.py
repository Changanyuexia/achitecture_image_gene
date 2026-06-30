#!/usr/bin/env python3
from __future__ import annotations

import argparse
import html
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path


NODE_STROKES = {"#1d7fe2", "#168038", "#f08a00", "#1357a8", "#607d8b", "#2f3e46", "#2f80ed", "#3498db", "#111111"}
MAX_WARNINGS_PER_CODE = 80
CANVAS_EDGE_SAFE_MARGIN = 24.0


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate rendered SVG geometry for layout safety.")
    parser.add_argument("svg_path", type=Path)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    if args.svg_path.is_dir():
        result = validate_svg_geometry_dir(args.svg_path)
    else:
        result = validate_svg_geometry(args.svg_path)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    print(text)
    if not result["passed"]:
        raise SystemExit(1)


def validate_svg_geometry_dir(root_path: Path) -> dict:
    results = []
    for svg_path in sorted(root_path.rglob("*.svg")):
        check = validate_svg_geometry(svg_path)
        results.append({
            "path": str(svg_path),
            "passed": check.get("passed", False),
            "strict_passed": check.get("strict_passed", False),
            "errors": check.get("errors", []),
            "warnings": check.get("warnings", []),
        })
    total_errors = sum(len(item["errors"]) for item in results)
    return {
        "passed": total_errors == 0,
        "strict_passed": total_errors == 0 and all(not item["warnings"] for item in results),
        "total": len(results),
        "failed": sum(1 for item in results if item["errors"]),
        "warning_files": sum(1 for item in results if item["warnings"]),
        "results": results,
    }


def validate_svg_geometry(svg_path: Path) -> dict:
    root = ET.fromstring(svg_path.read_text(encoding="utf-8"))
    svg_bounds = collect_svg_bounds(root)
    nodes = collect_node_rects(root)
    containers = collect_container_rects(root)
    edge_labels = collect_edge_label_rects(root)
    text_boxes = collect_text_boxes(root)
    edge_primitives = collect_edge_primitives(root)
    polylines = [item["points"] for item in edge_primitives]
    errors: list[dict] = []
    warnings: list[dict] = []

    for index, a in enumerate(nodes):
        for b in nodes[index + 1:]:
            if rects_overlap(a, b, gap=2):
                errors.append({
                    "code": "node_overlap",
                    "message": f"node rectangles overlap: {a['id']} and {b['id']}",
                    "a": rect_public(a),
                    "b": rect_public(b),
                })

    for line_index, points in enumerate(polylines):
        length = polyline_length(points)
        direct = abs(points[-1][0] - points[0][0]) + abs(points[-1][1] - points[0][1])
        bends = max(0, len([p for p in points if p]) - 2)
        if direct > 20 and length > 120 and length / direct > 2.8:
            add_warning(warnings, {
                "code": "long_detour",
                "message": f"polyline {line_index} is {length / direct:.1f}x longer than its Manhattan distance",
                "polyline": line_index,
                "points": points,
            })
        if bends >= 6:
            add_warning(warnings, {
                "code": "too_many_bends",
                "message": f"polyline {line_index} has {bends} bends",
                "polyline": line_index,
                "points": points,
            })
        line_segments = list(zip(points, points[1:]))
        for seg_index, (seg_start, seg_end) in enumerate(line_segments):
            if nearly_zero_segment(seg_start, seg_end):
                continue
            edge_overlap = segment_canvas_edge_overlap(seg_start, seg_end, svg_bounds, CANVAS_EDGE_SAFE_MARGIN)
            if edge_overlap and edge_overlap["length"] > 16:
                add_warning(warnings, {
                    "code": "edge_runs_along_canvas_edge",
                    "message": f"polyline {line_index} runs too close to the canvas edge for {edge_overlap['length']:.1f}px",
                    "polyline": line_index,
                    "segment": [seg_start, seg_end],
                    "overlap": edge_overlap,
                })
            if not is_orthogonal(seg_start, seg_end):
                add_warning(warnings, {
                    "code": "non_orthogonal_segment",
                    "message": f"polyline {line_index} contains a diagonal segment",
                    "segment": [seg_start, seg_end],
                })
            for node in nodes:
                if segment_is_endpoint_attachment(seg_index, len(line_segments), points, node):
                    continue
                if segment_runs_through_rect(seg_start, seg_end, node, margin=5):
                    add_warning(warnings, {
                        "code": "edge_runs_under_node",
                        "message": f"polyline {line_index} crosses node rectangle {node['id']}",
                        "segment": [seg_start, seg_end],
                        "node": rect_public(node),
                    })
                    break
            for node in nodes:
                if is_wide_bus_node(node):
                    continue
                overlap = segment_border_overlap(seg_start, seg_end, node, tolerance=2.5)
                if not overlap or overlap["length"] <= 4:
                    continue
                if segment_is_endpoint_attachment(seg_index, len(line_segments), points, node) and overlap["length"] <= 4:
                    continue
                add_warning(warnings, {
                    "code": "edge_touches_node_border",
                    "message": f"polyline {line_index} runs along node border {node['id']} for {overlap['length']:.1f}px",
                    "polyline": line_index,
                    "segment": [seg_start, seg_end],
                    "node": rect_public(node),
                    "overlap": overlap,
                })
                break
            for node in nodes:
                if is_wide_bus_node(node):
                    continue
                near_overlap = segment_near_rect_border(seg_start, seg_end, node, band=14.0)
                if not near_overlap or near_overlap["length"] <= 22:
                    continue
                if segment_is_endpoint_attachment(seg_index, len(line_segments), points, node):
                    continue
                add_warning(warnings, {
                    "code": "edge_runs_too_close_to_node_border",
                    "message": f"polyline {line_index} runs {near_overlap['gap']:.1f}px from node border {node['id']}",
                    "polyline": line_index,
                    "segment": [seg_start, seg_end],
                    "node": rect_public(node),
                    "overlap": near_overlap,
                })
                break
            for container in containers:
                overlap = segment_border_overlap(seg_start, seg_end, container, tolerance=2.0)
                if overlap and overlap["length"] > 18:
                    add_warning(warnings, {
                        "code": "edge_overlaps_container_border",
                        "message": f"polyline {line_index} overlaps container border for {overlap['length']:.1f}px",
                        "polyline": line_index,
                        "segment": [seg_start, seg_end],
                        "container": rect_public(container),
                        "overlap": overlap,
                    })
                    break
                safety_overlap = segment_container_safety_band_overlap(seg_start, seg_end, container, band=8.0)
                if safety_overlap and safety_overlap["length"] > 32:
                    add_warning(warnings, {
                        "code": "edge_runs_in_container_safety_band",
                        "message": f"polyline {line_index} runs inside container safety band for {safety_overlap['length']:.1f}px",
                        "polyline": line_index,
                        "segment": [seg_start, seg_end],
                        "container": rect_public(container),
                        "overlap": safety_overlap,
                    })
                    break
            for label_index, label in enumerate(edge_labels):
                if segment_runs_through_rect(seg_start, seg_end, label, margin=2):
                    errors.append({
                        "code": "edge_runs_through_label",
                        "message": f"polyline {line_index} crosses edge label {label_index}",
                        "polyline": line_index,
                        "segment": [seg_start, seg_end],
                        "label": rect_public(label),
                    })
                    break
            for text_index, text_box in enumerate(text_boxes):
                if point_in_any_rect(rect_center(text_box), nodes):
                    continue
                if segment_runs_through_rect(seg_start, seg_end, text_box, margin=1.5):
                    errors.append({
                        "code": "edge_runs_through_text",
                        "message": f"polyline {line_index} crosses text label {text_index}: {text_box.get('text', '')}",
                        "polyline": line_index,
                        "segment": [seg_start, seg_end],
                        "text": rect_public(text_box),
                    })
                    break

    for a_index, a_points in enumerate(polylines):
        for b_index, b_points in enumerate(polylines[a_index + 1:], start=a_index + 1):
            a_kind = edge_primitives[a_index].get("kind", "") if a_index < len(edge_primitives) else ""
            b_kind = edge_primitives[b_index].get("kind", "") if b_index < len(edge_primitives) else ""
            if normalize_points(a_points) == normalize_points(b_points):
                add_warning(warnings, {
                    "code": "duplicate_polyline",
                    "message": f"polyline {a_index} duplicates polyline {b_index}",
                    "a": a_index,
                    "b": b_index,
                    "points": a_points,
                })
            for a_seg in indexed_segments(a_points):
                for b_seg in indexed_segments(b_points):
                    overlap = collinear_overlap(a_seg, b_seg, tolerance=1.5)
                    if overlap and overlap["length"] > 20:
                        a_primitive = edge_primitives[a_index] if a_index < len(edge_primitives) else {}
                        b_primitive = edge_primitives[b_index] if b_index < len(edge_primitives) else {}
                        if primitives_share_endpoint_node(a_primitive, b_primitive) and overlap["length"] <= 160:
                            continue
                        add_warning(warnings, {
                            "code": "overlapping_edge_segment",
                            "message": f"polyline {a_index} overlaps polyline {b_index} for {overlap['length']:.1f}px",
                            "a": a_index,
                            "b": b_index,
                            "overlap": overlap,
                        })
                    crossing = orthogonal_crossing(a_seg, b_seg)
                    if crossing:
                        if "feedback" in {a_kind, b_kind}:
                            continue
                        if any(point_in_rect((crossing["x"], crossing["y"]), expand_rect(node, 24)) for node in nodes):
                            continue
                        add_warning(warnings, {
                            "code": "edge_crossing",
                            "message": f"polyline {a_index} crosses polyline {b_index}",
                            "a": a_index,
                            "b": b_index,
                            "point": crossing,
                        })
                    near_parallel = near_parallel_overlap(a_seg, b_seg)
                    if near_parallel:
                        add_warning(warnings, {
                            "code": "near_parallel_edge_segment",
                            "message": f"polyline {a_index} runs too close to polyline {b_index}",
                            "a": a_index,
                            "b": b_index,
                            "overlap": near_parallel,
                        })

    endpoint_buckets: dict[tuple[int, int], list[int]] = {}
    for line_index, points in enumerate(polylines):
        for endpoint in [points[0], points[-1]]:
            key = (round(endpoint[0] / 4), round(endpoint[1] / 4))
            endpoint_buckets.setdefault(key, []).append(line_index)
    for key, line_indexes in endpoint_buckets.items():
        unique_indexes = sorted(set(line_indexes))
        if len(unique_indexes) >= 4:
            add_warning(warnings, {
                "code": "port_congestion",
                "message": f"{len(unique_indexes)} polylines share one endpoint bucket",
                "bucket": key,
                "polylines": unique_indexes,
            })
    arrow_endpoints = [
        (line_index, primitive["points"][-1])
        for line_index, primitive in enumerate(edge_primitives)
        if primitive.get("has_marker_end") and primitive.get("points")
    ]
    for index, (a_line, a_point) in enumerate(arrow_endpoints):
        clustered = [a_line]
        for b_line, b_point in arrow_endpoints[index + 1:]:
            if point_distance(a_point, b_point) < 26:
                clustered.append(b_line)
        if len(clustered) >= 2:
            add_warning(warnings, {
                "code": "arrowhead_cluster",
                "message": "arrowheads are visually clustered",
                "polylines": sorted(clustered),
                "point": {"x": round(a_point[0], 1), "y": round(a_point[1], 1)},
            })

    node_by_id = {node["node_id"]: node for node in nodes if node.get("node_id")}
    for line_index, primitive in enumerate(edge_primitives):
        source_id = primitive.get("source")
        target_id = primitive.get("target")
        points = primitive["points"]
        if not source_id and not target_id:
            # Fan-in/fan-out bus trunks are intentionally anonymous. Their geometry
            # is covered by overlap/crossing checks above.
            continue
        if source_id and source_id in node_by_id and not primitive.get("source_boundary"):
            if not endpoint_attaches_rect(points[0], node_by_id[source_id]):
                add_warning(warnings, {
                    "code": "edge_source_endpoint_detached",
                    "message": f"polyline {line_index} does not visibly leave source node {source_id}",
                    "polyline": line_index,
                    "source": source_id,
                    "endpoint": points[0],
                    "node": rect_public(node_by_id[source_id]),
                })
        elif source_id and not primitive.get("source_boundary"):
            add_warning(warnings, {
                "code": "edge_source_node_missing",
                "message": f"polyline {line_index} references missing source node {source_id}",
                "polyline": line_index,
                "source": source_id,
            })
        if target_id and target_id in node_by_id and primitive.get("has_marker_end") and not primitive.get("target_boundary"):
            if not endpoint_attaches_rect(points[-1], node_by_id[target_id]):
                add_warning(warnings, {
                    "code": "edge_target_endpoint_detached",
                    "message": f"polyline {line_index} does not visibly enter target node {target_id}",
                    "polyline": line_index,
                    "target": target_id,
                    "endpoint": points[-1],
                    "node": rect_public(node_by_id[target_id]),
                })
        elif target_id and primitive.get("has_marker_end") and not primitive.get("target_boundary"):
            add_warning(warnings, {
                "code": "edge_target_node_missing",
                "message": f"polyline {line_index} references missing target node {target_id}",
                "polyline": line_index,
                "target": target_id,
            })

    if len(polylines) > max(40, len(nodes) * 2):
        add_warning(warnings, {
            "code": "edge_density",
            "message": f"many rendered polylines: {len(polylines)} for {len(nodes)} node rectangles",
        })

    for label_index, label in enumerate(edge_labels):
        label_center = rect_center(label)
        if polylines:
            nearest_edge_distance = min(
                point_to_polyline_distance(label_center, points)
                for points in polylines
            )
            if nearest_edge_distance > 72:
                add_warning(warnings, {
                    "code": "edge_label_far_from_edge",
                    "message": f"edge label {label_index} is {nearest_edge_distance:.1f}px from the nearest edge",
                    "label": rect_public(label),
                    "distance": nearest_edge_distance,
                })
        for node in nodes:
            if rects_overlap(label, node, gap=3):
                errors.append({
                    "code": "edge_label_overlaps_node",
                    "message": f"edge label {label_index} overlaps node rectangle {node['id']}",
                    "label": rect_public(label),
                    "node": rect_public(node),
                })
                break
        for container in containers:
            title_band = {
                **container,
                "h": min(58, container["h"]),
            }
            if rects_overlap(label, title_band, gap=3):
                errors.append({
                    "code": "edge_label_overlaps_container_title",
                    "message": f"edge label {label_index} overlaps container title band",
                    "label": rect_public(label),
                    "container": rect_public(container),
                })
                break
            if rects_overlap(label, expand_rect(container, 2), gap=0) and not point_in_rect(rect_center(label), container):
                add_warning(warnings, {
                    "code": "edge_label_touches_container_border",
                    "message": f"edge label {label_index} touches container border",
                    "label": rect_public(label),
                    "container": rect_public(container),
                })
                break

    for text_index, text_box in enumerate(text_boxes):
        owner_nodes = [node for node in nodes if point_in_rect(rect_center(text_box), expand_rect(node, 2))]
        if not owner_nodes:
            continue
        owner = owner_nodes[0]
        if not rect_contains(expand_rect(owner, 2), text_box):
            errors.append({
                "code": "node_text_overflows_box",
                "message": f"text {text_index} overflows its containing node: {text_box.get('text', '')}",
                "text": rect_public(text_box),
                "node": rect_public(owner),
            })
    for text_index, text_box in enumerate(text_boxes):
        if point_in_any_rect(rect_center(text_box), nodes):
            continue
        for node in nodes:
            if rects_overlap(text_box, node, gap=2):
                errors.append({
                    "code": "free_text_overlaps_node",
                    "message": f"free text {text_index} overlaps node rectangle {node['id']}: {text_box.get('text', '')}",
                    "text": rect_public(text_box),
                    "node": rect_public(node),
                })
                break

    return {
        "passed": not errors,
        "strict_passed": not errors and not warnings,
        "errors": errors,
        "warnings": warnings,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "node_rect_count": len(nodes),
        "container_rect_count": len(containers),
        "text_box_count": len(text_boxes),
        "polyline_count": len(polylines),
    }


def collect_svg_bounds(root: ET.Element) -> dict[str, float]:
    width = parse_float(root.attrib.get("width"))
    height = parse_float(root.attrib.get("height"))
    view_box = root.attrib.get("viewBox", "")
    if (width <= 0 or height <= 0) and view_box:
        parts = [parse_float(part) for part in re.split(r"[\s,]+", view_box.strip()) if part]
        if len(parts) == 4:
            return {"x": parts[0], "y": parts[1], "w": parts[2], "h": parts[3]}
    return {"x": 0.0, "y": 0.0, "w": width, "h": height}


def collect_node_rects(root: ET.Element) -> list[dict]:
    nodes = []
    counter = 0
    for group in root.iter():
        if local_name(group.tag) != "g":
            continue
        classes = group.attrib.get("class", "")
        group_node_id = group.attrib.get("data-node", "")
        if "node" not in classes.split() and not group_node_id:
            continue
        bbox = element_group_bbox(group)
        if not bbox:
            continue
        title = ""
        for child in group:
            if local_name(child.tag) == "title":
                title = "".join(child.itertext()).strip()
                break
        node_id = html.unescape(group_node_id or title)
        nodes.append({"id": node_id or f"node_{counter}", "node_id": node_id, **bbox})
        counter += 1
    for elem in root.iter():
        if local_name(elem.tag) != "rect":
            continue
        stroke = read_style_value(elem, "stroke").lower()
        fill = read_style_value(elem, "fill").lower()
        if read_style_value(elem, "stroke-dasharray"):
            continue
        x = parse_float(elem.attrib.get("x"))
        y = parse_float(elem.attrib.get("y"))
        w = parse_float(elem.attrib.get("width"))
        h = parse_float(elem.attrib.get("height"))
        if None in {x, y, w, h}:
            continue
        assert x is not None and y is not None and w is not None and h is not None
        node_id = elem.attrib.get("data-node", "")
        is_tall_side_node = 42 <= w <= 130 and 150 < h <= 340
        if not node_id and (w > 520 or (h > 150 and not is_tall_side_node) or w < 34 or h < 28):
            continue
        # Skip lane title bars; they share lane strokes but are much wider than nodes.
        if not node_id and h <= 44 and w > 300:
            continue
        if not node_id and h > 95 and w > 300:
            continue
        if stroke and stroke not in NODE_STROKES and fill in {"none", "transparent", ""}:
            continue
        if not node_id and rect_inside_collected_group((x, y, w, h), nodes):
            continue
        nodes.append({"id": node_id or f"rect_{counter}", "node_id": node_id, "x": x, "y": y, "w": w, "h": h})
        counter += 1
    return nodes


def rect_inside_collected_group(
    rect: tuple[float, float, float, float],
    nodes: list[dict],
    tolerance: float = 1.0,
) -> bool:
    x, y, w, h = rect
    for node in nodes:
        if not node.get("node_id"):
            continue
        nx, ny, nw, nh = node["x"], node["y"], node["w"], node["h"]
        if (
            x >= nx - tolerance
            and y >= ny - tolerance
            and x + w <= nx + nw + tolerance
            and y + h <= ny + nh + tolerance
        ):
            return True
    return False


def is_wide_bus_node(node: dict) -> bool:
    return node.get("w", 0) > 500 and node.get("h", 0) <= 90


def element_group_bbox(group: ET.Element) -> dict | None:
    boxes = []
    for elem in group.iter():
        name = local_name(elem.tag)
        if name == "text":
            continue
        if name == "ellipse":
            cx = parse_float(elem.attrib.get("cx"))
            cy = parse_float(elem.attrib.get("cy"))
            rx = parse_float(elem.attrib.get("rx"))
            ry = parse_float(elem.attrib.get("ry"))
            if None not in {cx, cy, rx, ry}:
                assert cx is not None and cy is not None and rx is not None and ry is not None
                boxes.append({"x": cx - rx, "y": cy - ry, "w": rx * 2, "h": ry * 2})
        elif name == "rect":
            x = parse_float(elem.attrib.get("x"))
            y = parse_float(elem.attrib.get("y"))
            w = parse_float(elem.attrib.get("width"))
            h = parse_float(elem.attrib.get("height"))
            if None not in {x, y, w, h}:
                assert x is not None and y is not None and w is not None and h is not None
                boxes.append({"x": x, "y": y, "w": w, "h": h})
        elif name == "polygon":
            points = parse_svg_points(elem.attrib.get("points", ""))
            if points:
                boxes.append(points_bbox(points))
        elif name == "path":
            if read_style_value(elem, "fill").lower() == "none":
                continue
            points = parse_all_coordinate_pairs(elem.attrib.get("d", ""))
            if points:
                boxes.append(points_bbox(points))
    if not boxes:
        return None
    min_x = min(box["x"] for box in boxes)
    min_y = min(box["y"] for box in boxes)
    max_x = max(box["x"] + box["w"] for box in boxes)
    max_y = max(box["y"] + box["h"] for box in boxes)
    return {"x": min_x, "y": min_y, "w": max_x - min_x, "h": max_y - min_y}


def points_bbox(points: list[tuple[float, float]]) -> dict:
    min_x = min(point[0] for point in points)
    min_y = min(point[1] for point in points)
    max_x = max(point[0] for point in points)
    max_y = max(point[1] for point in points)
    return {"x": min_x, "y": min_y, "w": max_x - min_x, "h": max_y - min_y}


def parse_all_coordinate_pairs(raw: str) -> list[tuple[float, float]]:
    values = [float(item) for item in re.findall(r"-?\d+(?:\.\d+)?", raw)]
    return list(zip(values[0::2], values[1::2]))


def collect_edge_primitives(root: ET.Element) -> list[dict]:
    primitives = []
    for elem in root.iter():
        if local_name(elem.tag) == "polyline":
            raw = elem.attrib.get("points", "")
            points = parse_svg_points(raw)
        elif local_name(elem.tag) == "path":
            if not read_style_value(elem, "stroke"):
                continue
            if read_style_value(elem, "fill").lower() != "none":
                continue
            points = parse_moveline_path(elem.attrib.get("d", ""))
        else:
            continue
        if len(points) < 2:
            continue
        primitives.append({
            "points": points,
            "source": elem.attrib.get("data-source", ""),
            "target": elem.attrib.get("data-target", ""),
            "kind": elem.attrib.get("data-kind", ""),
            "source_boundary": elem.attrib.get("data-source-boundary", "") == "true",
            "target_boundary": elem.attrib.get("data-target-boundary", "") == "true",
            "has_marker_end": bool(elem.attrib.get("marker-end") or read_style_value(elem, "marker-end")),
        })
    return primitives


def parse_svg_points(raw: str) -> list[tuple[float, float]]:
    points = []
    for item in raw.strip().split():
        if "," not in item:
            continue
        x, y = item.split(",", 1)
        try:
            points.append((float(x), float(y)))
        except ValueError:
            continue
    return points


def collect_container_rects(root: ET.Element) -> list[dict]:
    containers = []
    counter = 0
    for elem in root.iter():
        if local_name(elem.tag) != "rect":
            continue
        dashed = bool(read_style_value(elem, "stroke-dasharray"))
        x = parse_float(elem.attrib.get("x"))
        y = parse_float(elem.attrib.get("y"))
        w = parse_float(elem.attrib.get("width"))
        h = parse_float(elem.attrib.get("height"))
        if None in {x, y, w, h}:
            continue
        assert x is not None and y is not None and w is not None and h is not None
        is_main_container = w >= 220 and h >= 150 and w < 1480 and h < 700
        is_compound_group = dashed and w >= 120 and h >= 70
        if is_main_container or is_compound_group:
            containers.append({"id": f"container_{counter}", "x": x, "y": y, "w": w, "h": h})
            counter += 1
    return containers


def collect_edge_label_rects(root: ET.Element) -> list[dict]:
    labels = []
    counter = 0
    for elem in root.iter():
        if local_name(elem.tag) != "rect":
            continue
        classes = elem.attrib.get("class", "")
        if "edge-label-bg" not in classes.split():
            continue
        x = parse_float(elem.attrib.get("x"))
        y = parse_float(elem.attrib.get("y"))
        w = parse_float(elem.attrib.get("width"))
        h = parse_float(elem.attrib.get("height"))
        if None in {x, y, w, h}:
            continue
        assert x is not None and y is not None and w is not None and h is not None
        labels.append({"id": f"edge_label_{counter}", "x": x, "y": y, "w": w, "h": h})
        counter += 1
    return labels


def collect_text_boxes(root: ET.Element) -> list[dict]:
    boxes = []
    counter = 0
    for elem in root.iter():
        if local_name(elem.tag) != "text":
            continue
        font_size = parse_float(read_style_value(elem, "font-size")) or 12.0
        anchor = read_style_value(elem, "text-anchor") or "start"
        tspans = [child for child in elem if local_name(child.tag) == "tspan"]
        if tspans:
            for tspan in tspans:
                text = html.unescape("".join(tspan.itertext()).strip())
                if not text:
                    continue
                x = parse_float(tspan.attrib.get("x")) or parse_float(elem.attrib.get("x"))
                y = parse_float(tspan.attrib.get("y")) or parse_float(elem.attrib.get("y"))
                if x is None or y is None:
                    continue
                boxes.append(text_bbox(text, x, y, font_size, anchor, counter))
                counter += 1
            continue
        text = html.unescape("".join(elem.itertext()).strip())
        if not text:
            continue
        x = parse_float(elem.attrib.get("x"))
        y = parse_float(elem.attrib.get("y"))
        if x is None or y is None:
            continue
        boxes.append(text_bbox(text, x, y, font_size, anchor, counter))
        counter += 1
    return boxes


def text_bbox(text: str, x: float, baseline_y: float, font_size: float, anchor: str, index: int) -> dict:
    width = estimate_text_width(text, font_size)
    if anchor == "middle":
        left = x - width / 2
    elif anchor == "end":
        left = x - width
    else:
        left = x
    return {
        "id": f"text_{index}",
        "x": left,
        "y": baseline_y - font_size * 0.88,
        "w": width,
        "h": font_size * 1.18,
        "text": text,
    }


def estimate_text_width(text: str, font_size: float) -> float:
    width = 0.0
    for char in text:
        if char.isspace():
            width += font_size * 0.33
        elif ord(char) < 128:
            width += font_size * 0.56
        else:
            width += font_size * 0.92
    return width


def collect_polylines(root: ET.Element) -> list[list[tuple[float, float]]]:
    polylines = []
    for elem in root.iter():
        if local_name(elem.tag) != "polyline":
            continue
        raw = elem.attrib.get("points", "")
        points = []
        for item in raw.strip().split():
            if "," not in item:
                continue
            x, y = item.split(",", 1)
            points.append((float(x), float(y)))
        if len(points) >= 2:
            polylines.append(points)
    return polylines


def collect_path_polylines(root: ET.Element) -> list[list[tuple[float, float]]]:
    polylines = []
    for elem in root.iter():
        if local_name(elem.tag) != "path":
            continue
        if not read_style_value(elem, "stroke"):
            continue
        raw = elem.attrib.get("d", "")
        points = parse_moveline_path(raw)
        if len(points) >= 2:
            polylines.append(points)
    return polylines


def parse_moveline_path(raw: str) -> list[tuple[float, float]]:
    tokens = re.findall(r"[ML]|-?\d+(?:\.\d+)?", raw)
    points: list[tuple[float, float]] = []
    index = 0
    command = ""
    while index < len(tokens):
        token = tokens[index]
        if token in {"M", "L"}:
            command = token
            index += 1
            continue
        if command in {"M", "L"} and index + 1 < len(tokens):
            try:
                points.append((float(tokens[index]), float(tokens[index + 1])))
            except ValueError:
                pass
            index += 2
        else:
            index += 1
    return points


def read_style_value(elem: ET.Element, name: str) -> str:
    if name in elem.attrib:
        return str(elem.attrib[name])
    style = elem.attrib.get("style", "")
    for item in style.split(";"):
        if ":" not in item:
            continue
        key, value = item.split(":", 1)
        if key.strip() == name:
            return value.strip()
    return ""


def parse_float(value: str | None) -> float | None:
    if value is None:
        return None
    match = re.match(r"^-?\d+(?:\.\d+)?", value)
    return float(match.group(0)) if match else None


def rects_overlap(a: dict, b: dict, gap: float = 0) -> bool:
    return not (
        a["x"] + a["w"] + gap <= b["x"]
        or b["x"] + b["w"] + gap <= a["x"]
        or a["y"] + a["h"] + gap <= b["y"]
        or b["y"] + b["h"] + gap <= a["y"]
    )


def rect_contains(outer: dict, inner: dict) -> bool:
    return (
        outer["x"] <= inner["x"]
        and outer["y"] <= inner["y"]
        and outer["x"] + outer["w"] >= inner["x"] + inner["w"]
        and outer["y"] + outer["h"] >= inner["y"] + inner["h"]
    )


def point_in_any_rect(point: tuple[float, float], rects: list[dict]) -> bool:
    return any(point_in_rect(point, rect) for rect in rects)


def expand_rect(rect: dict, amount: float) -> dict:
    return {
        **rect,
        "x": rect["x"] - amount,
        "y": rect["y"] - amount,
        "w": rect["w"] + amount * 2,
        "h": rect["h"] + amount * 2,
    }


def point_in_rect(point: tuple[float, float], rect: dict) -> bool:
    x, y = point
    return rect["x"] <= x <= rect["x"] + rect["w"] and rect["y"] <= y <= rect["y"] + rect["h"]


def endpoint_attaches_rect(point: tuple[float, float], rect: dict, tolerance: float = 9.5) -> bool:
    x, y = point
    left = rect["x"]
    right = rect["x"] + rect["w"]
    top = rect["y"]
    bottom = rect["y"] + rect["h"]
    near_vertical_side = (abs(x - left) <= tolerance or abs(x - right) <= tolerance) and top - tolerance <= y <= bottom + tolerance
    near_horizontal_side = (abs(y - top) <= tolerance or abs(y - bottom) <= tolerance) and left - tolerance <= x <= right + tolerance
    if near_vertical_side or near_horizontal_side:
        return True
    # Data-store cylinders annotate only the body rect. Allow endpoints on the
    # ellipse lips to still count as visually attached to the node.
    return point_in_rect(point, expand_rect(rect, tolerance))


def rect_center(rect: dict) -> tuple[float, float]:
    return rect["x"] + rect["w"] / 2, rect["y"] + rect["h"] / 2


def point_to_polyline_distance(point: tuple[float, float], points: list[tuple[float, float]]) -> float:
    return min(
        point_to_segment_distance(point, start, end)
        for start, end in zip(points, points[1:])
        if not nearly_zero_segment(start, end)
    )


def point_to_segment_distance(
    point: tuple[float, float],
    start: tuple[float, float],
    end: tuple[float, float],
) -> float:
    px, py = point
    x1, y1 = start
    x2, y2 = end
    if abs(x1 - x2) <= 0.5:
        lo, hi = sorted((y1, y2))
        clamped_y = min(hi, max(lo, py))
        return abs(px - x1) + abs(py - clamped_y)
    if abs(y1 - y2) <= 0.5:
        lo, hi = sorted((x1, x2))
        clamped_x = min(hi, max(lo, px))
        return abs(py - y1) + abs(px - clamped_x)
    # The renderer should emit orthogonal segments; keep a fallback for malformed paths.
    return min(abs(px - x1) + abs(py - y1), abs(px - x2) + abs(py - y2))


def segment_intersects_rect(a: tuple[float, float], b: tuple[float, float], rect: dict) -> bool:
    if point_in_rect(a, rect) or point_in_rect(b, rect):
        return True
    x1, y1 = a
    x2, y2 = b
    left = rect["x"]
    right = rect["x"] + rect["w"]
    top = rect["y"]
    bottom = rect["y"] + rect["h"]
    if abs(x1 - x2) < 1e-6:
        x = x1
        return left <= x <= right and ranges_overlap(y1, y2, top, bottom)
    if abs(y1 - y2) < 1e-6:
        y = y1
        return top <= y <= bottom and ranges_overlap(x1, x2, left, right)
    return line_intersects_rect(a, b, rect)


def segment_runs_through_rect(a: tuple[float, float], b: tuple[float, float], rect: dict, margin: float = 4) -> bool:
    inner = {
        **rect,
        "x": rect["x"] + margin,
        "y": rect["y"] + margin,
        "w": max(0, rect["w"] - margin * 2),
        "h": max(0, rect["h"] - margin * 2),
    }
    if inner["w"] <= 0 or inner["h"] <= 0:
        return False
    if point_in_rect(a, expand_rect(rect, 3)) or point_in_rect(b, expand_rect(rect, 3)):
        return False
    if abs(a[0] - b[0]) < 1e-6:
        x = a[0]
        if not inner["x"] <= x <= inner["x"] + inner["w"]:
            return False
        return interval_overlap_length(a[1], b[1], inner["y"], inner["y"] + inner["h"]) > 8
    if abs(a[1] - b[1]) < 1e-6:
        y = a[1]
        if not inner["y"] <= y <= inner["y"] + inner["h"]:
            return False
        return interval_overlap_length(a[0], b[0], inner["x"], inner["x"] + inner["w"]) > 8
    return segment_intersects_rect(a, b, inner)


def ranges_overlap(a: float, b: float, c: float, d: float) -> bool:
    lo1, hi1 = sorted((a, b))
    lo2, hi2 = sorted((c, d))
    return max(lo1, lo2) <= min(hi1, hi2)


def interval_overlap_length(a: float, b: float, c: float, d: float) -> float:
    lo1, hi1 = sorted((a, b))
    lo2, hi2 = sorted((c, d))
    return max(0.0, min(hi1, hi2) - max(lo1, lo2))


def line_intersects_rect(a: tuple[float, float], b: tuple[float, float], rect: dict) -> bool:
    x = rect["x"]
    y = rect["y"]
    w = rect["w"]
    h = rect["h"]
    edges = [
        ((x, y), (x + w, y)),
        ((x + w, y), (x + w, y + h)),
        ((x + w, y + h), (x, y + h)),
        ((x, y + h), (x, y)),
    ]
    return any(segments_intersect(a, b, c, d) for c, d in edges)


def segments_intersect(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float], d: tuple[float, float]) -> bool:
    def orient(p: tuple[float, float], q: tuple[float, float], r: tuple[float, float]) -> float:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    o1 = orient(a, b, c)
    o2 = orient(a, b, d)
    o3 = orient(c, d, a)
    o4 = orient(c, d, b)
    return o1 * o2 <= 0 and o3 * o4 <= 0


def nearly_zero_segment(a: tuple[float, float], b: tuple[float, float]) -> bool:
    return abs(a[0] - b[0]) < 1e-6 and abs(a[1] - b[1]) < 1e-6


def is_orthogonal(a: tuple[float, float], b: tuple[float, float]) -> bool:
    return abs(a[0] - b[0]) < 1e-6 or abs(a[1] - b[1]) < 1e-6


def polyline_length(points: list[tuple[float, float]]) -> float:
    return sum(abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in zip(points, points[1:]))


def point_distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5


def normalize_points(points: list[tuple[float, float]]) -> tuple[tuple[int, int], ...]:
    return tuple((round(x), round(y)) for x, y in points)


def primitives_share_endpoint_node(a: dict, b: dict) -> bool:
    a_nodes = {str(a.get("source") or ""), str(a.get("target") or "")} - {""}
    b_nodes = {str(b.get("source") or ""), str(b.get("target") or "")} - {""}
    return bool(a_nodes & b_nodes)


def indexed_segments(points: list[tuple[float, float]]) -> list[dict]:
    result = []
    for index, (a, b) in enumerate(zip(points, points[1:])):
        if nearly_zero_segment(a, b):
            continue
        result.append({"index": index, "a": a, "b": b})
    return result


def collinear_overlap(a_seg: dict, b_seg: dict, tolerance: float = 1.0) -> dict | None:
    a = a_seg["a"]
    b = a_seg["b"]
    c = b_seg["a"]
    d = b_seg["b"]
    tolerance = max(tolerance, 2.5)
    if abs(a[1] - b[1]) < tolerance and abs(c[1] - d[1]) < tolerance and abs(a[1] - c[1]) < tolerance:
        length = interval_overlap_length(a[0], b[0], c[0], d[0])
        if length <= 0:
            return None
        return {"orientation": "h", "y": round((a[1] + c[1]) / 2, 1), "length": length}
    if abs(a[0] - b[0]) < tolerance and abs(c[0] - d[0]) < tolerance and abs(a[0] - c[0]) < tolerance:
        length = interval_overlap_length(a[1], b[1], c[1], d[1])
        if length <= 0:
            return None
        return {"orientation": "v", "x": round((a[0] + c[0]) / 2, 1), "length": length}
    return None


def near_parallel_overlap(a_seg: dict, b_seg: dict) -> dict | None:
    a, b = a_seg["a"], a_seg["b"]
    c, d = b_seg["a"], b_seg["b"]
    if abs(a[1] - b[1]) < 0.5 and abs(c[1] - d[1]) < 0.5:
        gap = abs(a[1] - c[1])
        if gap <= 2 or gap > 14:
            return None
        length = interval_overlap_length(a[0], b[0], c[0], d[0])
        if length > 48:
            return {"orientation": "h", "gap": round(gap, 1), "length": round(length, 1)}
    if abs(a[0] - b[0]) < 0.5 and abs(c[0] - d[0]) < 0.5:
        gap = abs(a[0] - c[0])
        if gap <= 2 or gap > 14:
            return None
        length = interval_overlap_length(a[1], b[1], c[1], d[1])
        if length > 48:
            return {"orientation": "v", "gap": round(gap, 1), "length": round(length, 1)}
    return None


def segment_border_overlap(
    a: tuple[float, float],
    b: tuple[float, float],
    rect: dict,
    tolerance: float = 1.0,
) -> dict | None:
    if abs(a[1] - b[1]) < tolerance:
        y = (a[1] + b[1]) / 2
        if abs(y - rect["y"]) < tolerance:
            length = interval_overlap_length(a[0], b[0], rect["x"], rect["x"] + rect["w"])
            return {"orientation": "h", "side": "top", "length": length} if length > 0 else None
        if abs(y - (rect["y"] + rect["h"])) < tolerance:
            length = interval_overlap_length(a[0], b[0], rect["x"], rect["x"] + rect["w"])
            return {"orientation": "h", "side": "bottom", "length": length} if length > 0 else None
    if abs(a[0] - b[0]) < tolerance:
        x = (a[0] + b[0]) / 2
        if abs(x - rect["x"]) < tolerance:
            length = interval_overlap_length(a[1], b[1], rect["y"], rect["y"] + rect["h"])
            return {"orientation": "v", "side": "left", "length": length} if length > 0 else None
        if abs(x - (rect["x"] + rect["w"])) < tolerance:
            length = interval_overlap_length(a[1], b[1], rect["y"], rect["y"] + rect["h"])
            return {"orientation": "v", "side": "right", "length": length} if length > 0 else None
    return None


def segment_canvas_edge_overlap(
    a: tuple[float, float],
    b: tuple[float, float],
    bounds: dict[str, float],
    margin: float,
) -> dict | None:
    x1, y1 = a
    x2, y2 = b
    left = bounds["x"]
    top = bounds["y"]
    right = bounds["x"] + bounds["w"]
    bottom = bounds["y"] + bounds["h"]
    if abs(x1 - x2) < 0.5:
        x = x1
        if x - left < margin:
            length = interval_overlap_length(y1, y2, top, bottom)
            return {"orientation": "v", "side": "left", "gap": round(x - left, 1), "length": round(length, 1)} if length > 0 else None
        if right - x < margin:
            length = interval_overlap_length(y1, y2, top, bottom)
            return {"orientation": "v", "side": "right", "gap": round(right - x, 1), "length": round(length, 1)} if length > 0 else None
    if abs(y1 - y2) < 0.5:
        y = y1
        if y - top < margin:
            length = interval_overlap_length(x1, x2, left, right)
            return {"orientation": "h", "side": "top", "gap": round(y - top, 1), "length": round(length, 1)} if length > 0 else None
        if bottom - y < margin:
            length = interval_overlap_length(x1, x2, left, right)
            return {"orientation": "h", "side": "bottom", "gap": round(bottom - y, 1), "length": round(length, 1)} if length > 0 else None
    return None


def segment_near_rect_border(
    a: tuple[float, float],
    b: tuple[float, float],
    rect: dict,
    band: float = 14.0,
) -> dict | None:
    x1, y1 = a
    x2, y2 = b
    rx, ry, rw, rh = rect["x"], rect["y"], rect["w"], rect["h"]
    if abs(y1 - y2) < 0.5:
        y = y1
        candidates = [
            ("top", abs(y - ry), ry),
            ("bottom", abs(y - (ry + rh)), ry + rh),
        ]
        side, gap, _border = min(candidates, key=lambda item: item[1])
        if gap <= 2.5 or gap > band:
            return None
        length = interval_overlap_length(x1, x2, rx, rx + rw)
        if length <= 0:
            return None
        return {"orientation": "h", "side": side, "gap": round(gap, 1), "length": round(length, 1)}
    if abs(x1 - x2) < 0.5:
        x = x1
        candidates = [
            ("left", abs(x - rx), rx),
            ("right", abs(x - (rx + rw)), rx + rw),
        ]
        side, gap, _border = min(candidates, key=lambda item: item[1])
        if gap <= 2.5 or gap > band:
            return None
        length = interval_overlap_length(y1, y2, ry, ry + rh)
        if length <= 0:
            return None
        return {"orientation": "v", "side": side, "gap": round(gap, 1), "length": round(length, 1)}
    return None


def segment_container_safety_band_overlap(
    a: tuple[float, float],
    b: tuple[float, float],
    rect: dict,
    band: float = 8.0,
) -> dict | None:
    x1, y1 = a
    x2, y2 = b
    rx, ry, rw, rh = rect["x"], rect["y"], rect["w"], rect["h"]
    if abs(y1 - y2) < 0.5:
        y = y1
        if not (ry - band <= y <= ry + band or ry + rh - band <= y <= ry + rh + band):
            return None
        length = interval_overlap_length(x1, x2, rx, rx + rw)
        if length <= 0:
            return None
        side = "top" if abs(y - ry) <= abs(y - (ry + rh)) else "bottom"
        return {"side": side, "length": length}
    if abs(x1 - x2) < 0.5:
        x = x1
        if not (rx - band <= x <= rx + band or rx + rw - band <= x <= rx + rw + band):
            return None
        length = interval_overlap_length(y1, y2, ry, ry + rh)
        if length <= 0:
            return None
        side = "left" if abs(x - rx) <= abs(x - (rx + rw)) else "right"
        return {"side": side, "length": length}
    return None


def segment_is_endpoint_attachment(segment_index: int, segment_count: int, points: list[tuple[float, float]], node: dict) -> bool:
    if segment_index == 0 and point_in_rect(points[0], expand_rect(node, 3)):
        return True
    if segment_index == segment_count - 1 and point_in_rect(points[-1], expand_rect(node, 3)):
        return True
    if segment_index <= 1 and (
        point_in_rect(points[segment_index], expand_rect(node, 3))
        or point_in_rect(points[segment_index + 1], expand_rect(node, 3))
    ):
        return True
    if segment_index >= segment_count - 2 and (
        point_in_rect(points[segment_index], expand_rect(node, 3))
        or point_in_rect(points[segment_index + 1], expand_rect(node, 3))
    ):
        return True
    return False


def orthogonal_crossing(a_seg: dict, b_seg: dict) -> dict | None:
    a = a_seg["a"]
    b = a_seg["b"]
    c = b_seg["a"]
    d = b_seg["b"]
    horizontal = None
    vertical = None
    if abs(a[1] - b[1]) < 1e-6 and abs(c[0] - d[0]) < 1e-6:
        horizontal = (a, b)
        vertical = (c, d)
    elif abs(a[0] - b[0]) < 1e-6 and abs(c[1] - d[1]) < 1e-6:
        horizontal = (c, d)
        vertical = (a, b)
    if not horizontal or not vertical:
        return None
    (h1, h2), (v1, v2) = horizontal, vertical
    x = v1[0]
    y = h1[1]
    if not between_strict(x, h1[0], h2[0], pad=3) or not between_strict(y, v1[1], v2[1], pad=3):
        return None
    return {"x": round(x, 1), "y": round(y, 1)}


def between_strict(value: float, a: float, b: float, pad: float = 0) -> bool:
    lo, hi = sorted((a, b))
    return lo + pad < value < hi - pad


def add_warning(warnings: list[dict], warning: dict) -> None:
    code = warning.get("code")
    if sum(1 for item in warnings if item.get("code") == code) >= MAX_WARNINGS_PER_CODE:
        return
    warnings.append(warning)


def rect_public(rect: dict) -> dict:
    return {key: rect[key] for key in ["x", "y", "w", "h"]}


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


if __name__ == "__main__":
    main()
