#!/usr/bin/env python3
from __future__ import annotations

from datetime import date, timedelta
import json
from pathlib import Path
import re
import subprocess
import sys


PROJECT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = PROJECT_DIR / "data" / "mock_stress_ir"
OUT_DIR = PROJECT_DIR / "outputs" / "safety_check" / "mock_stress"


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    results = []
    for index in range(1, 11):
        name = f"gantt_{index:02d}_case"
        ir = make_ir(index)
        ir_path = DATA_DIR / f"{name}.json"
        ir_path.write_text(json.dumps(ir, ensure_ascii=False, indent=2), encoding="utf-8")
        cmd = [
            sys.executable,
            str(PROJECT_DIR / "scripts" / "render_gantt.py"),
            str(ir_path),
            "--out-dir",
            str(OUT_DIR),
            "--run-name",
            name,
        ]
        proc = subprocess.run(cmd, cwd=str(REPO_ROOT), text=True, capture_output=True)
        svg_path = OUT_DIR / name / f"{name}.svg"
        png_path = OUT_DIR / name / f"{name}.png"
        check = validate_svg_text(svg_path, expected_tasks=len(ir["tasks"]))
        results.append({
            "name": name,
            "returncode": proc.returncode,
            "passed": proc.returncode == 0 and png_path.exists() and not check["errors"],
            "svg": str(svg_path),
            "png": str(png_path),
            "check": check,
            "stderr": proc.stderr[-500:],
        })
    summary_path = OUT_DIR / "summary.json"
    summary_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"summary": str(summary_path), "total": len(results), "failing": [r for r in results if not r["passed"]]}, ensure_ascii=False, indent=2))
    if any(not item["passed"] for item in results):
        raise SystemExit(1)


def make_ir(index: int) -> dict:
    start = date(2026, 6, 1)
    task_count = 4 + index % 5
    tasks = []
    dependencies = []
    cursor = start
    statuses = ["done", "active", "planned", "planned", "risk"]
    for i in range(task_count):
        duration = 12 + (i * 5 + index) % 20
        task_start = cursor
        task_end = task_start + timedelta(days=duration)
        tasks.append({
            "id": f"t{i+1}",
            "label": f"阶段{i+1}任务{'长名称压力测试' if i == task_count - 1 and index % 2 == 0 else ''}",
            "owner": f"责任组{(i % 4) + 1}",
            "start": task_start.isoformat(),
            "end": task_end.isoformat(),
            "status": statuses[i % len(statuses)],
        })
        if i:
            dependencies.append({"source": f"t{i}", "target": f"t{i+1}"})
        cursor = task_start + timedelta(days=8 + index % 6)
    end = max(date.fromisoformat(task["end"]) for task in tasks) + timedelta(days=15)
    return {
        "schema_version": "time_ir/v1",
        "diagram_type": "甘特图",
        "title": f"Mock 甘特图 {index:02d}",
        "date_range": {"start": start.isoformat(), "end": end.isoformat()},
        "tasks": tasks,
        "dependencies": dependencies,
        "milestones": [
            {"date": (start + timedelta(days=25)).isoformat(), "label": "评审"},
            {"date": (end - timedelta(days=6)).isoformat(), "label": "交付"},
        ],
    }


def validate_svg_text(svg_path: Path, expected_tasks: int) -> dict:
    errors = []
    if not svg_path.exists():
        return {"errors": ["missing_svg"]}
    text = svg_path.read_text(encoding="utf-8")
    if text.count("<rect") < expected_tasks:
        errors.append("too_few_rects")
    if text.count("<polyline") < max(0, expected_tasks - 1):
        errors.append("too_few_dependency_lines")
    if "NaN" in text or "None" in text:
        errors.append("invalid_coordinate_text")
    if dependency_lines_cross_task_bars(text):
        errors.append("dependency_line_crosses_task_bar")
    if dependency_lines_overlap_phase_frames(text):
        errors.append("dependency_line_overlaps_phase_frame")
    return {"errors": errors}


def dependency_lines_cross_task_bars(svg: str) -> bool:
    rects = []
    for match in re.finditer(r'<rect[^>]+>', svg):
        tag = match.group(0)
        fill = read_attr(tag, "fill")
        if fill in {"#ffffff", "none"}:
            continue
        x = read_float(tag, "x")
        y = read_float(tag, "y")
        w = read_float(tag, "width")
        h = read_float(tag, "height")
        if None in {x, y, w, h}:
            continue
        if 18 <= h <= 34 and w >= 18:
            rects.append((x, y, w, h))
    for match in re.finditer(r'<polyline[^>]+stroke="#EF4444"[^>]+>', svg):
        points = parse_points(read_attr(match.group(0), "points") or "")
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            if abs(y1 - y2) > 0.5:
                continue
            y = y1
            lo, hi = sorted((x1, x2))
            for rx, ry, rw, rh in rects:
                inner_y1 = ry + rh * 0.25
                inner_y2 = ry + rh * 0.75
                if inner_y1 <= y <= inner_y2 and max(lo, rx + 4) < min(hi, rx + rw - 4):
                    return True
    return False


def dependency_lines_overlap_phase_frames(svg: str) -> bool:
    phases = []
    for match in re.finditer(r'<rect[^>]+stroke-dasharray="[^"]+"[^>]+>', svg):
        tag = match.group(0)
        x = read_float(tag, "x")
        y = read_float(tag, "y")
        w = read_float(tag, "width")
        h = read_float(tag, "height")
        if None in {x, y, w, h}:
            continue
        if w >= 40 and h >= 35:
            phases.append((x, y, w, h))
    for match in re.finditer(r'<polyline[^>]+stroke="#EF4444"[^>]+>', svg):
        points = parse_points(read_attr(match.group(0), "points") or "")
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            for px, py, pw, ph in phases:
                if abs(y1 - y2) <= 0.5 and (abs(y1 - py) <= 2 or abs(y1 - (py + ph)) <= 2):
                    if interval_overlap(x1, x2, px, px + pw) > 8:
                        return True
                if abs(x1 - x2) <= 0.5 and (abs(x1 - px) <= 2 or abs(x1 - (px + pw)) <= 2):
                    if interval_overlap(y1, y2, py, py + ph) > 8:
                        return True
    return False


def interval_overlap(a1: float, a2: float, b1: float, b2: float) -> float:
    return max(0.0, min(max(a1, a2), max(b1, b2)) - max(min(a1, a2), min(b1, b2)))


def read_attr(tag: str, name: str) -> str | None:
    match = re.search(rf'{name}="([^"]*)"', tag)
    return match.group(1) if match else None


def read_float(tag: str, name: str) -> float | None:
    value = read_attr(tag, name)
    if value is None:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def parse_points(value: str) -> list[tuple[float, float]]:
    points = []
    for item in value.split():
        if "," not in item:
            continue
        x, y = item.split(",", 1)
        try:
            points.append((float(x), float(y)))
        except ValueError:
            continue
    return points


if __name__ == "__main__":
    main()
