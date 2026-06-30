#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import date, datetime
import html
import json
import math
import shutil
import subprocess
from pathlib import Path


WIDTH = 1300
FONT = "PingFang SC, Microsoft YaHei, sans-serif"
TYPE_STYLE = {
    "方案": ("#2F6690", "#245070"),
    "需求": ("#D9A66E", "#A36E36"),
    "设计": ("#7D62A6", "#5A4380"),
    "测试": ("#C84E4E", "#983434"),
    "检查": ("#F39B5B", "#B7642D"),
    "文档": ("#6E956A", "#4F714B"),
    "验收": ("#4D6A4D", "#364E36"),
}
STATUS_STYLE = {
    "done": ("#4CAF50", "#2E7D32"),
    "active": ("#2F80ED", "#0B5CAD"),
    "planned": ("#F6B343", "#B7791F"),
    "risk": ("#E55353", "#A61B1B"),
}
PHASE_COLORS = ["#9B7ACB", "#F59E73", "#6F8F72", "#5E8ED6"]


def main() -> None:
    parser = argparse.ArgumentParser(description="Render time primitive Gantt charts.")
    parser.add_argument("ir_path", type=Path)
    parser.add_argument("--out-dir", type=Path, default=Path("dataset_build/time/outputs/safety_check"))
    parser.add_argument("--run-name", default="gantt_latest")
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
    tasks = list(ir.get("tasks", []))
    if not tasks:
        raise ValueError("gantt ir requires tasks")

    start = parse_date(ir.get("date_range", {}).get("start") or min(task["start"] for task in tasks))
    end = parse_date(ir.get("date_range", {}).get("end") or max(task["end"] for task in tasks))
    if end <= start:
        end = start.replace(year=start.year + 1)

    total_days = max(1, (end - start).days)
    left_label_w = 168
    right_pad = 92 if ir.get("legend", True) else 54
    chart_x = left_label_w + 32
    chart_w = WIDTH - chart_x - right_pad
    top = 76
    axis_h = 52
    row_h = 58
    row_gap = 8
    chart_bottom = top + axis_h + len(tasks) * row_h + 12
    height = chart_bottom + 74

    def x_of(day: date) -> float:
        return chart_x + ((day - start).days / total_days) * chart_w

    task_boxes: dict[str, dict[str, float]] = {}
    task_index = {task["id"]: index for index, task in enumerate(tasks) if "id" in task}
    phase_boxes: list[dict[str, float]] = []

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" viewBox="0 0 {WIDTH} {height}">',
        "<defs>",
        '<marker id="arrow-red" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L0,8 L7,4 z" fill="#EF4444"/></marker>',
        '<marker id="arrow-gray" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L0,7 L6,3 z" fill="#6B7280"/></marker>',
        "</defs>",
        '<rect x="0" y="0" width="100%" height="100%" fill="#ffffff"/>',
        f'<text x="{WIDTH / 2}" y="38" text-anchor="middle" font-size="24" font-weight="700" font-family="{FONT}" fill="#2F3437">{esc(ir.get("title", "项目进度甘特图"))}</text>',
    ]

    for month in month_ticks(start, end):
        x = x_of(month)
        parts.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{chart_bottom}" stroke="#E5E7EB" stroke-width="1"/>')
        parts.append(
            f'<text x="{x:.1f}" y="{chart_bottom + 36}" transform="rotate(-35 {x:.1f} {chart_bottom + 36})" '
            f'text-anchor="end" font-size="12" font-family="{FONT}" fill="#374151">{month.year}年{month.month:02d}月</text>'
        )

    for index, task in enumerate(tasks):
        y = top + axis_h + index * row_h
        cy = y + row_h / 2
        parts.append(f'<line x1="{chart_x - 14}" y1="{y + row_h}" x2="{chart_x + chart_w}" y2="{y + row_h}" stroke="#F1F5F9" stroke-width="1"/>')
        parts.append(f'<text x="{chart_x - 22}" y="{cy + 5}" text-anchor="end" font-size="13" font-family="{FONT}" fill="#111827">{esc(task.get("label", ""))}</text>')
        x1 = x_of(parse_date(task["start"]))
        x2 = x_of(parse_date(task["end"]))
        width = max(18.0, x2 - x1)
        color, stroke = style_for_task(task)
        h = 30
        parts.append(f'<rect x="{x1:.1f}" y="{cy - h/2:.1f}" width="{width:.1f}" height="{h}" rx="0" fill="{color}" stroke="{stroke}" stroke-width="1.2"/>')
        label = task.get("bar_label") or duration_label(parse_date(task["start"]), parse_date(task["end"]))
        parts.append(f'<text x="{x1 + width / 2:.1f}" y="{cy + 4:.1f}" text-anchor="middle" font-size="11" font-family="{FONT}" fill="#ffffff">{esc(label)}</text>')
        task_boxes[task["id"]] = {
            "x1": x1,
            "x2": x1 + width,
            "y1": cy - h / 2,
            "y2": cy + h / 2,
            "cy": cy,
            "row": float(index),
        }

    for p_index, phase in enumerate(normalize_phases(ir, tasks)):
        ids = [task_id for task_id in phase.get("task_ids", []) if task_id in task_index]
        if not ids:
            continue
        rows = [task_index[task_id] for task_id in ids]
        color = phase.get("color") or PHASE_COLORS[p_index % len(PHASE_COLORS)]
        x1 = x_of(parse_date(phase.get("start") or min(tasks[row]["start"] for row in rows))) - 12
        x2 = x_of(parse_date(phase.get("end") or max(tasks[row]["end"] for row in rows))) + 12
        y1 = top + axis_h + min(rows) * row_h + row_gap
        y2 = top + axis_h + (max(rows) + 1) * row_h - row_gap
        parts.append(
            f'<rect x="{x1:.1f}" y="{y1:.1f}" width="{max(28, x2 - x1):.1f}" height="{max(28, y2 - y1):.1f}" '
            f'rx="0" fill="none" stroke="{color}" stroke-width="1.3" stroke-dasharray="6 4" opacity="0.82"/>'
        )
        phase_boxes.append({"x1": x1, "x2": x2, "y1": y1, "y2": y2})
        label_x = x1 + 10
        label_y = max(top + 14, y1 - 6)
        label_text = esc(phase.get("label", ""))
        bg_w = max(48, len(str(phase.get("label", ""))) * 13)
        parts.append(f'<rect x="{label_x - 4:.1f}" y="{label_y - 13:.1f}" width="{bg_w:.1f}" height="17" fill="#ffffff" opacity="0.88"/>')
        parts.append(f'<text x="{label_x:.1f}" y="{label_y:.1f}" font-size="12" font-family="{FONT}" fill="{color}">{label_text}</text>')

    today = ir.get("today") or ir.get("current_date")
    if today:
        x = x_of(parse_date(today))
        if chart_x <= x <= chart_x + chart_w:
            parts.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{chart_bottom}" stroke="#FF6B6B" stroke-width="2"/>')
            parts.append(f'<text x="{x + 8:.1f}" y="{top + 14}" font-size="10" font-family="{FONT}" fill="#EF4444">当前进度</text>')
            parts.append(f'<text x="{x + 8:.1f}" y="{top + 28}" font-size="10" font-family="{FONT}" fill="#EF4444">{parse_date(today).year}年{parse_date(today).month}月</text>')

    for dep in ir.get("dependencies", []):
        points = dependency_points(task_boxes, dep)
        if not points:
            continue
        points = nudge_phase_border_runs(points, phase_boxes)
        point_attr = " ".join(f"{x:.1f},{y:.1f}" for x, y in compress_points(points))
        parts.append(f'<polyline points="{point_attr}" fill="none" stroke="#EF4444" stroke-width="1.2" stroke-dasharray="4 4" marker-end="url(#arrow-red)"/>')

    for milestone in ir.get("milestones", []):
        place = milestone_position(milestone, task_boxes, x_of(parse_date(milestone["date"])), chart_bottom)
        if not place:
            continue
        x, y = place
        r = 6
        points = f"{x:.1f},{y-r:.1f} {x+r:.1f},{y:.1f} {x:.1f},{y+r:.1f} {x-r:.1f},{y:.1f}"
        parts.append(f'<polygon points="{points}" fill="#EF4444"/>')
        parts.append(f'<text x="{x + 10:.1f}" y="{y - 6:.1f}" font-size="10" font-family="{FONT}" fill="#EF4444">{esc(milestone.get("label", ""))}</text>')

    if ir.get("legend", True):
        render_legend(parts, ir, chart_x + chart_w - 62, top + 8)

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def style_for_task(task: dict) -> tuple[str, str]:
    task_type = task.get("type") or task.get("category")
    if task_type in TYPE_STYLE:
        return TYPE_STYLE[task_type]
    return STATUS_STYLE.get(task.get("status"), STATUS_STYLE["planned"])


def normalize_phases(ir: dict, tasks: list[dict]) -> list[dict]:
    phases = list(ir.get("phases", []))
    if phases:
        return phases
    if not tasks:
        return []
    split = max(1, math.ceil(len(tasks) / 3))
    result = []
    labels = ["前期阶段", "中期阶段", "后期阶段"]
    for index in range(0, len(tasks), split):
        group = tasks[index:index + split]
        result.append({
            "label": labels[min(len(result), len(labels) - 1)],
            "task_ids": [task["id"] for task in group if "id" in task],
            "start": min(task["start"] for task in group),
            "end": max(task["end"] for task in group),
        })
    return result


def dependency_points(task_boxes: dict[str, dict[str, float]], dep: dict) -> list[tuple[float, float]]:
    source = dep.get("source")
    target = dep.get("target")
    if source not in task_boxes or target not in task_boxes:
        return []
    s = task_boxes[source]
    t = task_boxes[target]
    start = (s["x2"], s["cy"])
    target_y = t["y1"] if t["cy"] > s["cy"] else t["y2"]
    if t["cy"] > s["cy"] and t["x1"] >= s["x2"] - 12:
        channel_x = min(max((s["x2"] + t["x1"]) / 2, s["x2"] + 7), t["x1"] + 10)
        channel_x = clear_vertical_task_channel(channel_x, s, t, task_boxes)
        return edge_entry_points(start, channel_x, s["cy"], t, target_y)
    if t["cy"] < s["cy"] and t["x1"] >= s["x2"] - 12:
        channel_x = min(max((s["x2"] + t["x1"]) / 2, s["x2"] + 7), t["x1"] + 10)
        channel_x = clear_vertical_task_channel(channel_x, s, t, task_boxes)
        return edge_entry_points(start, channel_x, s["cy"], t, target_y)
    if t["x1"] >= s["x2"] + 16:
        channel_x = clear_vertical_task_channel(t["x1"] - 10, s, t, task_boxes)
        return edge_entry_points(start, channel_x, s["cy"], t, target_y)
    lane_y = min(s["y1"], t["y1"]) - 12 if t["cy"] >= s["cy"] else max(s["y2"], t["y2"]) + 12
    tx = min(max(t["x1"] + 10, s["x2"] + 10), t["x2"] - 10)
    return [start, (s["x2"] + 10, s["cy"]), (s["x2"] + 10, lane_y), (tx, lane_y), (tx, target_y)]


def edge_entry_points(
    start: tuple[float, float],
    channel_x: float,
    source_y: float,
    target_box: dict[str, float],
    target_y: float,
) -> list[tuple[float, float]]:
    entry_x = min(max(channel_x, target_box["x1"] + 10), target_box["x2"] - 10)
    if abs(entry_x - channel_x) <= 1:
        return [start, (channel_x, source_y), (channel_x, target_y)]
    stub_y = target_y - 12 if target_y <= target_box["cy"] else target_y + 12
    return [start, (channel_x, source_y), (channel_x, stub_y), (entry_x, stub_y), (entry_x, target_y)]


def nudge_phase_border_runs(points: list[tuple[float, float]], phase_boxes: list[dict[str, float]]) -> list[tuple[float, float]]:
    """Keep red dependency lines from riding dashed phase borders."""
    if len(points) < 3 or not phase_boxes:
        return points
    nudged = list(points)
    gap = 8.0
    tolerance = 2.0
    for phase in phase_boxes:
        for index in range(len(nudged) - 1):
            start = nudged[index]
            end = nudged[index + 1]
            if abs(start[1] - end[1]) <= 0.5:
                y = start[1]
                overlap = horizontal_overlap(start[0], end[0], phase["x1"], phase["x2"])
                if overlap <= 8:
                    continue
                if abs(y - phase["y1"]) <= tolerance:
                    nudged[index] = (start[0], phase["y1"] + gap)
                    nudged[index + 1] = (end[0], phase["y1"] + gap)
                elif abs(y - phase["y2"]) <= tolerance:
                    nudged[index] = (start[0], phase["y2"] - gap)
                    nudged[index + 1] = (end[0], phase["y2"] - gap)
            elif abs(start[0] - end[0]) <= 0.5:
                x = start[0]
                overlap = vertical_overlap(start[1], end[1], phase["y1"], phase["y2"])
                if overlap <= 8:
                    continue
                if abs(x - phase["x1"]) <= tolerance:
                    nudged[index] = (phase["x1"] + gap, start[1])
                    nudged[index + 1] = (phase["x1"] + gap, end[1])
                elif abs(x - phase["x2"]) <= tolerance:
                    nudged[index] = (phase["x2"] - gap, start[1])
                    nudged[index + 1] = (phase["x2"] - gap, end[1])
    return compress_points(nudged)


def horizontal_overlap(a1: float, a2: float, b1: float, b2: float) -> float:
    return max(0.0, min(max(a1, a2), max(b1, b2)) - max(min(a1, a2), min(b1, b2)))


def vertical_overlap(a1: float, a2: float, b1: float, b2: float) -> float:
    return max(0.0, min(max(a1, a2), max(b1, b2)) - max(min(a1, a2), min(b1, b2)))


def clear_vertical_task_channel(
    channel_x: float,
    source_box: dict[str, float],
    target_box: dict[str, float],
    task_boxes: dict[str, dict[str, float]],
) -> float:
    y1, y2 = sorted((source_box["cy"], target_box["cy"]))
    blockers = []
    for box in task_boxes.values():
        if box is source_box or box is target_box:
            continue
        if box["y2"] <= y1 + 4 or box["y1"] >= y2 - 4:
            continue
        if box["x1"] - 6 <= channel_x <= box["x2"] + 6:
            blockers.append(box)
    if not blockers:
        return channel_x
    return max(channel_x, max(box["x2"] for box in blockers) + 14)


def milestone_position(milestone: dict, task_boxes: dict[str, dict[str, float]], x: float, chart_bottom: float) -> tuple[float, float] | None:
    task_id = milestone.get("task_id") or milestone.get("task")
    if task_id and task_id in task_boxes:
        box = task_boxes[task_id]
        return x, box["cy"] - 18
    return x, chart_bottom + 24


def render_legend(parts: list[str], ir: dict, x: float, y: float) -> None:
    used = []
    for task in ir.get("tasks", []):
        task_type = task.get("type") or task.get("category")
        if task_type in TYPE_STYLE and task_type not in used:
            used.append(task_type)
    if not used:
        return
    parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="58" height="{26 + len(used) * 18}" fill="#ffffff" stroke="#D1D5DB" stroke-width="1"/>')
    parts.append(f'<text x="{x + 8:.1f}" y="{y + 16:.1f}" font-size="10" font-family="{FONT}" fill="#111827">评审类型</text>')
    for index, item in enumerate(used):
        color, _ = TYPE_STYLE[item]
        yy = y + 32 + index * 18
        parts.append(f'<rect x="{x + 8:.1f}" y="{yy - 9:.1f}" width="16" height="8" fill="{color}"/>')
        parts.append(f'<text x="{x + 29:.1f}" y="{yy - 1:.1f}" font-size="10" font-family="{FONT}" fill="#111827">{esc(item)}</text>')


def parse_date(value: str) -> date:
    return datetime.strptime(str(value), "%Y-%m-%d").date()


def duration_label(start: date, end: date) -> str:
    months = max(0.1, (end - start).days / 30.0)
    return f"{months:.1f}个月"


def month_ticks(start: date, end: date) -> list[date]:
    ticks: list[date] = []
    cursor = date(start.year, start.month, 1)
    if cursor < start:
        cursor = date(cursor.year + 1, 1, 1) if cursor.month == 12 else date(cursor.year, cursor.month + 1, 1)
    while cursor <= end:
        ticks.append(cursor)
        cursor = date(cursor.year + 1, 1, 1) if cursor.month == 12 else date(cursor.year, cursor.month + 1, 1)
    return ticks


def compress_points(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    if len(points) < 3:
        return points
    compressed = [points[0]]
    for point in points[1:]:
        if point != compressed[-1]:
            compressed.append(point)
    result = [compressed[0]]
    for index in range(1, len(compressed) - 1):
        prev = result[-1]
        curr = compressed[index]
        nxt = compressed[index + 1]
        if (abs(prev[0] - curr[0]) < 0.01 and abs(curr[0] - nxt[0]) < 0.01) or (
            abs(prev[1] - curr[1]) < 0.01 and abs(curr[1] - nxt[1]) < 0.01
        ):
            continue
        result.append(curr)
    result.append(compressed[-1])
    return result


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


if __name__ == "__main__":
    main()
