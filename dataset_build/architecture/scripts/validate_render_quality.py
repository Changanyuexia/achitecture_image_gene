#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET


def main() -> None:
    parser = argparse.ArgumentParser(description="Check generic render quality metrics for generated draw.io XML files.")
    parser.add_argument("paths", nargs="+", type=Path, help="XML files or directories containing XML files.")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    xml_paths = collect_xml_paths(args.paths)
    results = [quality_report(path) for path in xml_paths]
    payload = {
        "total": len(results),
        "failed": sum(1 for result in results if result["errors"]),
        "warning_count": sum(1 for result in results if result["warnings"]),
        "results": results,
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    print(text)
    if any(result["errors"] for result in results):
        sys.exit(1)


def collect_xml_paths(paths: list[Path]) -> list[Path]:
    xml_paths: list[Path] = []
    for path in paths:
        if path.is_dir():
            xml_paths.extend(sorted(path.rglob("*.xml")))
        elif path.suffix == ".xml":
            xml_paths.append(path)
    return sorted(set(xml_paths))


def quality_report(path: Path) -> dict[str, object]:
    root = ET.fromstring(path.read_text(encoding="utf-8"))
    graph_model = root.find("./diagram/mxGraphModel")
    graph_root = root.find("./diagram/mxGraphModel/root")
    if graph_model is None or graph_root is None:
        return {"path": str(path), "errors": ["missing_graph_model"], "warnings": []}

    page_width = float(graph_model.get("pageWidth", "0") or 0)
    page_height = float(graph_model.get("pageHeight", "0") or 0)
    boxes: list[tuple[float, float, float, float, str]] = []
    boxes_by_id: dict[str, tuple[float, float, float, float, str]] = {}
    label_boxes: list[tuple[float, float, float, float]] = []
    for cell in graph_root.findall("mxCell"):
        if cell.get("vertex") != "1":
            continue
        geo = cell.find("mxGeometry")
        if geo is None:
            continue
        x = float(geo.get("x", "0") or 0)
        y = float(geo.get("y", "0") or 0)
        w = float(geo.get("width", "0") or 0)
        h = float(geo.get("height", "0") or 0)
        value = strip_text(cell.get("value", "") or "")
        boxes.append((x, y, w, h, value))
        boxes_by_id[cell.get("id", "")] = (x, y, w, h, value)
        if value:
            label_boxes.append((x, y, w, h))

    errors: list[str] = []
    warnings: list[str] = []
    if not boxes:
        errors.append("no_vertex_boxes")
        return {"path": str(path), "errors": errors, "warnings": warnings}

    min_x = min(x for x, _, _, _, _ in boxes)
    min_y = min(y for _, y, _, _, _ in boxes)
    max_x = max(x + w for x, _, w, _, _ in boxes)
    max_y = max(y + h for _, y, _, h, _ in boxes)
    bbox_width = max_x - min_x
    bbox_height = max_y - min_y
    aspect_ratio = bbox_width / max(1.0, bbox_height)
    page_area = max(1.0, page_width * page_height)
    bbox_area = max(1.0, bbox_width * bbox_height)
    label_area = sum(w * h for _, _, w, h in label_boxes)
    bbox_fill_ratio = bbox_area / page_area
    label_density = label_area / bbox_area
    max_vertical_gap = largest_vertical_gap(boxes)

    if bbox_fill_ratio < 0.55:
        warnings.append(f"low_bbox_fill_ratio:{bbox_fill_ratio:.2f}")
    if label_density < 0.12:
        warnings.append(f"low_label_density:{label_density:.2f}")
    if max_vertical_gap > max(120.0, bbox_height * 0.18):
        warnings.append(f"large_vertical_gap:{max_vertical_gap:.0f}")
    if aspect_ratio < 0.65 or aspect_ratio > 4.5:
        warnings.append(f"unusual_aspect_ratio:{aspect_ratio:.2f}")
    warnings.extend(layout_safety_warnings(graph_root, boxes_by_id, page_width, page_height))

    return {
        "path": str(path),
        "page": {"width": int(page_width), "height": int(page_height)},
        "bbox": {"width": int(bbox_width), "height": int(bbox_height)},
        "metrics": {
            "bbox_fill_ratio": round(bbox_fill_ratio, 3),
            "label_density": round(label_density, 3),
            "max_vertical_gap": int(max_vertical_gap),
            "aspect_ratio": round(aspect_ratio, 3),
        },
        "errors": errors,
        "warnings": warnings,
    }


def largest_vertical_gap(boxes: list[tuple[float, float, float, float, str]]) -> float:
    intervals = sorted((y, y + h) for _, y, _, h, value in boxes if value)
    if len(intervals) < 2:
        return 0.0
    max_gap = 0.0
    current_end = intervals[0][1]
    for start, end in intervals[1:]:
        if start > current_end:
            max_gap = max(max_gap, start - current_end)
        current_end = max(current_end, end)
    return max_gap


def layout_safety_warnings(
    graph_root: ET.Element,
    boxes_by_id: dict[str, tuple[float, float, float, float, str]],
    page_width: float,
    page_height: float,
) -> list[str]:
    warnings: list[str] = []
    for cell_id, (x, y, w, h, value) in boxes_by_id.items():
        if not value:
            continue
        if x < 6 or y < 6 or x + w > page_width - 6 or y + h > page_height - 6:
            warnings.append(f"vertex_near_page_edge:{cell_id}")

    edges = read_edge_polylines(graph_root, boxes_by_id)
    if not edges:
        return warnings

    arrow_points: list[tuple[float, float, str]] = []
    segments: list[tuple[tuple[float, float], tuple[float, float], str, set[str]]] = []
    for edge_id, points, incident_ids in edges:
        if len(points) < 2:
            continue
        arrow_points.append((points[-1][0], points[-1][1], edge_id))
        for start, end in zip(points, points[1:]):
            if point_distance(start, end) >= 4:
                segments.append((start, end, edge_id, incident_ids))

    for index, (ax, ay, edge_id) in enumerate(arrow_points):
        nearby = [other_id for bx, by, other_id in arrow_points if point_distance((ax, ay), (bx, by)) <= 12]
        if len(set(nearby)) >= 3:
            warnings.append(f"arrowhead_cluster:{edge_id}:{len(set(nearby))}")
            break

    for i, first in enumerate(segments):
        for second in segments[i + 1:]:
            if first[2] == second[2]:
                continue
            distance = near_parallel_distance(first[0], first[1], second[0], second[1])
            if distance is not None and distance <= 8:
                warnings.append(f"near_parallel_edge_segment:{first[2]}:{second[2]}:{distance:.1f}")
                break

    container_boxes = {
        cell_id: box
        for cell_id, box in boxes_by_id.items()
        if cell_id.startswith(("layer_bg_", "section_box_", "section_container_"))
    }
    for start, end, edge_id, incident_ids in segments:
        for cell_id, box in container_boxes.items():
            if cell_id in incident_ids:
                continue
            if segment_hugs_rect_border(start, end, box, tolerance=7, min_overlap=36):
                warnings.append(f"edge_segment_near_container_border:{edge_id}:{cell_id}")
                break

    return sorted(set(warnings))


def read_edge_polylines(
    graph_root: ET.Element,
    boxes_by_id: dict[str, tuple[float, float, float, float, str]],
) -> list[tuple[str, list[tuple[float, float]], set[str]]]:
    edges: list[tuple[str, list[tuple[float, float]], set[str]]] = []
    for cell in graph_root.findall("mxCell"):
        if cell.get("edge") != "1":
            continue
        edge_id = cell.get("id", "")
        source_id = cell.get("source", "")
        target_id = cell.get("target", "")
        incident_ids = {source_id, target_id} - {""}
        geo = cell.find("mxGeometry")
        points: list[tuple[float, float]] = []
        source_point = read_named_point(geo, "sourcePoint")
        target_point = read_named_point(geo, "targetPoint")
        if source_point is not None:
            points.append(source_point)
        elif source_id in boxes_by_id:
            points.append(rect_center(boxes_by_id[source_id]))
        if geo is not None:
            point_array = geo.find("Array[@as='points']")
            if point_array is not None:
                for point in point_array.findall("mxPoint"):
                    points.append((float(point.get("x", "0") or 0), float(point.get("y", "0") or 0)))
        if target_point is not None:
            points.append(target_point)
        elif target_id in boxes_by_id:
            points.append(rect_center(boxes_by_id[target_id]))
        if len(points) >= 2:
            edges.append((edge_id, points, incident_ids))
    return edges


def read_named_point(geo: ET.Element | None, name: str) -> tuple[float, float] | None:
    if geo is None:
        return None
    point = geo.find(f"mxPoint[@as='{name}']")
    if point is None:
        return None
    return (float(point.get("x", "0") or 0), float(point.get("y", "0") or 0))


def rect_center(box: tuple[float, float, float, float, str]) -> tuple[float, float]:
    x, y, w, h, _value = box
    return (x + w / 2, y + h / 2)


def point_distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def near_parallel_distance(
    a1: tuple[float, float],
    a2: tuple[float, float],
    b1: tuple[float, float],
    b2: tuple[float, float],
) -> float | None:
    a_horizontal = abs(a1[1] - a2[1]) <= 1.5
    b_horizontal = abs(b1[1] - b2[1]) <= 1.5
    a_vertical = abs(a1[0] - a2[0]) <= 1.5
    b_vertical = abs(b1[0] - b2[0]) <= 1.5
    if a_horizontal and b_horizontal:
        overlap = interval_overlap(sorted_pair(a1[0], a2[0]), sorted_pair(b1[0], b2[0]))
        if overlap >= 36:
            return abs(a1[1] - b1[1])
    if a_vertical and b_vertical:
        overlap = interval_overlap(sorted_pair(a1[1], a2[1]), sorted_pair(b1[1], b2[1]))
        if overlap >= 36:
            return abs(a1[0] - b1[0])
    return None


def segment_hugs_rect_border(
    start: tuple[float, float],
    end: tuple[float, float],
    box: tuple[float, float, float, float, str],
    tolerance: float,
    min_overlap: float,
) -> bool:
    x, y, w, h, _value = box
    if abs(start[1] - end[1]) <= 1.5:
        segment = sorted_pair(start[0], end[0])
        near_top = abs(start[1] - y) <= tolerance
        near_bottom = abs(start[1] - (y + h)) <= tolerance
        return (near_top or near_bottom) and interval_overlap(segment, (x, x + w)) >= min_overlap
    if abs(start[0] - end[0]) <= 1.5:
        segment = sorted_pair(start[1], end[1])
        near_left = abs(start[0] - x) <= tolerance
        near_right = abs(start[0] - (x + w)) <= tolerance
        return (near_left or near_right) and interval_overlap(segment, (y, y + h)) >= min_overlap
    return False


def sorted_pair(a: float, b: float) -> tuple[float, float]:
    return (a, b) if a <= b else (b, a)


def interval_overlap(a: tuple[float, float], b: tuple[float, float]) -> float:
    return max(0.0, min(a[1], b[1]) - max(a[0], b[0]))


def strip_text(value: str) -> str:
    import re

    text = re.sub(r"<br\s*/?>", "\n", value, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", text).strip()


if __name__ == "__main__":
    main()
