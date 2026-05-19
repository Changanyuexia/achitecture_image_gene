#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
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


def strip_text(value: str) -> str:
    import re

    text = re.sub(r"<br\s*/?>", "\n", value, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", text).strip()


if __name__ == "__main__":
    main()
