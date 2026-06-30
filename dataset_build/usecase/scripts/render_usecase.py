#!/usr/bin/env python3
from __future__ import annotations

import argparse
import html
import json
import math
import shutil
import subprocess
from pathlib import Path


WIDTH = 1100
FONT = "PingFang SC, Microsoft YaHei, sans-serif"


def main() -> None:
    parser = argparse.ArgumentParser(description="Render UML use case diagrams from use_case_ir.")
    parser.add_argument("ir_path", type=Path)
    parser.add_argument("--out-dir", type=Path, default=Path("dataset_build/usecase/outputs"))
    parser.add_argument("--run-name", default="")
    args = parser.parse_args()

    ir = json.loads(args.ir_path.read_text(encoding="utf-8"))
    run_name = args.run_name or args.ir_path.stem
    run_dir = args.out_dir / run_name
    run_dir.mkdir(parents=True, exist_ok=True)
    output_base = safe_filename(Path(run_name).name)

    svg = render(ir)
    svg_path = run_dir / f"{output_base}.svg"
    png_path = run_dir / f"{output_base}.png"
    svg_path.write_text(svg, encoding="utf-8")
    (run_dir / "usecase_ir.json").write_text(json.dumps(ir, ensure_ascii=False, indent=2), encoding="utf-8")

    rsvg = shutil.which("rsvg-convert") or ("/opt/homebrew/bin/rsvg-convert" if Path("/opt/homebrew/bin/rsvg-convert").exists() else "")
    if rsvg:
        subprocess.run([rsvg, str(svg_path), "-o", str(png_path)], check=True)

    print(json.dumps({"svg": str(svg_path), "png": str(png_path) if png_path.exists() else ""}, ensure_ascii=False, indent=2))


def render(ir: dict) -> str:
    actors = ir.get("actors", [])
    use_cases = ir.get("use_cases", [])
    relations = normalize_relations(ir.get("relations", []))
    if not actors:
        raise ValueError("use case IR must contain at least one actor")
    if not use_cases:
        raise ValueError("use case IR must contain at least one use case")

    system = ir.get("system", {}) or {}
    actor_positions, boundary, usecase_positions, height = layout(ir)

    parts = [svg_header(WIDTH, height, ir.get("title") or "UML用例图")]
    parts.append(draw_boundary(system.get("label") or "系统边界", boundary))

    for relation in relations:
        source = relation.get("source")
        target = relation.get("target")
        if source in actor_positions and target in usecase_positions:
            parts.append(draw_actor_association(actor_positions[source], usecase_positions[target]))
        elif source in usecase_positions and target in usecase_positions:
            parts.append(draw_usecase_relation(usecase_positions[source], usecase_positions[target], relation.get("kind", "include")))

    for actor in actors:
        if actor.get("id") in actor_positions:
            parts.append(draw_actor(actor.get("label", ""), actor_positions[actor["id"]]))
    for use_case in use_cases:
        if use_case.get("id") in usecase_positions:
            parts.append(draw_use_case(use_case.get("label", ""), usecase_positions[use_case["id"]]))

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def layout(ir: dict) -> tuple[dict[str, tuple[float, float]], tuple[float, float, float, float], dict[str, tuple[float, float, float, float]], int]:
    actors = ir.get("actors", [])
    use_cases = ir.get("use_cases", [])
    relations = normalize_relations(ir.get("relations", []))
    actor_ids = {actor.get("id") for actor in actors}
    actor_targets = unique_in_order(
        relation["target"]
        for relation in relations
        if relation.get("kind") == "association" and relation.get("source") in actor_ids
    )
    dependency_sources = {
        relation["source"]
        for relation in relations
        if relation.get("kind") in {"include", "extend", "generalization"}
    }
    primary_ids = unique_in_order([*actor_targets, *dependency_sources])
    primary_ids = [item for item in primary_ids if any(use_case.get("id") == item for use_case in use_cases)]
    secondary_ids = [use_case["id"] for use_case in use_cases if use_case.get("id") not in set(primary_ids)]

    primary_rows = max(1, len(primary_ids))
    # Use-case dependencies are semantic spokes, not a process grid. A two-column
    # layout makes parent->child dashed lines pass through sibling ellipses.
    # Keep secondary use cases in one vertical column for predictable clear lines.
    secondary_rows = max(1, len(secondary_ids))
    rows = max(primary_rows, secondary_rows)
    height = max(520, 180 + rows * 118)
    boundary = (270, 82, 780, height - 126)
    bx, by, bw, bh = boundary

    actor_positions: dict[str, tuple[float, float]] = {}
    left_actors = [actor for actor in actors if actor.get("side", "left") != "right"]
    right_actors = [actor for actor in actors if actor.get("side") == "right"]
    for index, actor in enumerate(left_actors):
        actor_positions[actor["id"]] = (118, by + 118 + index * 150)
    for index, actor in enumerate(right_actors):
        actor_positions[actor["id"]] = (WIDTH - 118, by + 118 + index * 150)

    usecase_positions: dict[str, tuple[float, float, float, float]] = {}
    ellipse_w = 188
    ellipse_h = 58
    primary_x = bx + 230
    secondary_x = bx + 520
    start_y = by + 105
    row_gap = 108
    if primary_ids:
        primary_step = min(128, max(92, (bh - 170) / max(1, len(primary_ids) - 1))) if len(primary_ids) > 1 else 0
        primary_start = by + 118 if len(primary_ids) > 1 else by + bh / 2
        for index, use_case_id in enumerate(primary_ids):
            cx = primary_x
            cy = primary_start + index * primary_step
            usecase_positions[use_case_id] = (cx - ellipse_w / 2, cy - ellipse_h / 2, ellipse_w, ellipse_h)

    for index, use_case_id in enumerate(secondary_ids):
        row = index
        cx = secondary_x
        cy = start_y + row * row_gap
        usecase_positions[use_case_id] = (cx - ellipse_w / 2, cy - ellipse_h / 2, ellipse_w, ellipse_h)

    missing_ids = [use_case["id"] for use_case in use_cases if use_case.get("id") not in usecase_positions]
    for index, use_case_id in enumerate(missing_ids):
        cx = primary_x
        cy = start_y + index * row_gap
        usecase_positions[use_case_id] = (cx - ellipse_w / 2, cy - ellipse_h / 2, ellipse_w, ellipse_h)
    return actor_positions, boundary, usecase_positions, height


def unique_in_order(values) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        item = str(value or "")
        if not item or item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result


def normalize_relations(relations: list[dict]) -> list[dict]:
    result = []
    seen: set[tuple[str, str, str]] = set()
    for relation in relations:
        source = str(relation.get("source") or "")
        target = str(relation.get("target") or "")
        kind = str(relation.get("kind") or "association")
        if not source or not target or source == target:
            continue
        key = (source, target, kind)
        if key in seen:
            continue
        seen.add(key)
        result.append({**relation, "source": source, "target": target, "kind": kind})
    return result


def draw_boundary(label: str, box: tuple[float, float, float, float]) -> str:
    x, y, w, h = box
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#ffffff" stroke="#111111" stroke-width="1.8"/>'
        f'<text x="{x + w / 2}" y="{y + 34}" text-anchor="middle" font-size="20" font-family="{FONT}" '
        f'font-weight="700" fill="#111111">{esc(label)}</text>'
    )


def draw_actor(label: str, pos: tuple[float, float]) -> str:
    x, y = pos
    return "\n".join([
        f'<circle cx="{x}" cy="{y - 42}" r="16" fill="#ffffff" stroke="#111111" stroke-width="1.8"/>',
        f'<line x1="{x}" y1="{y - 26}" x2="{x}" y2="{y + 18}" stroke="#111111" stroke-width="1.8"/>',
        f'<line x1="{x - 32}" y1="{y - 8}" x2="{x + 32}" y2="{y - 8}" stroke="#111111" stroke-width="1.8"/>',
        f'<line x1="{x}" y1="{y + 18}" x2="{x - 28}" y2="{y + 56}" stroke="#111111" stroke-width="1.8"/>',
        f'<line x1="{x}" y1="{y + 18}" x2="{x + 28}" y2="{y + 56}" stroke="#111111" stroke-width="1.8"/>',
        f'<text x="{x}" y="{y + 86}" text-anchor="middle" font-size="16" font-family="{FONT}" fill="#111111">{esc(label)}</text>',
    ])


def draw_use_case(label: str, box: tuple[float, float, float, float]) -> str:
    x, y, w, h = box
    cx, cy = x + w / 2, y + h / 2
    return (
        f'<ellipse cx="{cx}" cy="{cy}" rx="{w / 2}" ry="{h / 2}" fill="#ffffff" stroke="#111111" stroke-width="1.7"/>'
        f'{wrapped_text(label, cx, cy, 14, 9)}'
    )


def draw_actor_association(actor_pos: tuple[float, float], usecase_box: tuple[float, float, float, float]) -> str:
    ax, ay = actor_pos
    ux, uy, uw, uh = usecase_box
    ucx, ucy = ux + uw / 2, uy + uh / 2
    if ax < ucx:
        start = (ax + 34, ay - 8)
        end = (ux, ucy)
    else:
        start = (ax - 34, ay - 8)
        end = (ux + uw, ucy)
    return line(start, end, dashed=False, arrow=False)


def draw_usecase_relation(source_box: tuple[float, float, float, float], target_box: tuple[float, float, float, float], kind: str) -> str:
    sx, sy, sw, sh = source_box
    tx, ty, tw, th = target_box
    scx, scy = sx + sw / 2, sy + sh / 2
    tcx, tcy = tx + tw / 2, ty + th / 2
    horizontally_separated = sx + sw <= tx or tx + tw <= sx
    if horizontally_separated:
        start = (sx + sw if scx < tcx else sx, scy)
        end = (tx if scx < tcx else tx + tw, tcy)
        if abs(start[1] - end[1]) > 12:
            mid_x = (start[0] + end[0]) / 2
            return polyline([start, (mid_x, start[1]), (mid_x, end[1]), end], dashed=True, arrow=True)
    else:
        start = (scx, sy + sh if scy < tcy else sy)
        end = (tcx, ty if scy < tcy else ty + th)
    # Dense use-case diagrams become unreadable quickly when every dependency
    # edge carries text. The dashed arrow encodes include/extend in this
    # renderer; labels stay in the IR and can be surfaced by a future tooltip.
    return line(start, end, dashed=True, arrow=True)


def polyline(
    points: list[tuple[float, float]],
    dashed: bool,
    arrow: bool,
) -> str:
    dash = ' stroke-dasharray="6 5"' if dashed else ""
    marker = ' marker-end="url(#arrow-black)"' if arrow else ""
    point_text = " ".join(f"{x},{y}" for x, y in points)
    return f'<polyline points="{point_text}" fill="none" stroke="#111111" stroke-width="1.5"{dash}{marker}/>'


def line(
    start: tuple[float, float],
    end: tuple[float, float],
    dashed: bool,
    arrow: bool,
    label: str = "",
) -> str:
    dash = ' stroke-dasharray="6 5"' if dashed else ""
    marker = ' marker-end="url(#arrow-black)"' if arrow else ""
    label_svg = ""
    if label:
        mx, my = (start[0] + end[0]) / 2, (start[1] + end[1]) / 2
        label_svg = f'<text x="{mx}" y="{my - 8}" text-anchor="middle" font-size="12" font-family="{FONT}" fill="#111111">{esc(label)}</text>'
    return f'<line x1="{start[0]}" y1="{start[1]}" x2="{end[0]}" y2="{end[1]}" stroke="#111111" stroke-width="1.5"{dash}{marker}/>{label_svg}'


def wrapped_text(label: str, cx: float, cy: float, font_size: int, max_chars: int) -> str:
    text = str(label or "")
    lines = [text[i:i + max_chars] for i in range(0, len(text), max_chars)] or [""]
    if len(lines) > 2:
        lines = [lines[0], lines[1][: max(1, max_chars - 1)] + "..."]
    start = cy - (len(lines) - 1) * font_size * 0.58
    return "".join(
        f'<text x="{cx}" y="{start + index * font_size * 1.2}" text-anchor="middle" dominant-baseline="middle" '
        f'font-size="{font_size}" font-family="{FONT}" fill="#111111">{esc(line)}</text>'
        for index, line in enumerate(lines)
    )


def svg_header(width: int, height: int, title: str) -> str:
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        "<defs>",
        '<marker id="arrow-black" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L0,6 L7,3 z" fill="#111111"/></marker>',
        "</defs>",
        '<rect x="0" y="0" width="100%" height="100%" fill="#ffffff"/>',
        f'<text x="{width / 2}" y="34" text-anchor="middle" font-size="22" font-weight="700" font-family="{FONT}" fill="#111111">{esc(title)}</text>',
    ])


def esc(value: object) -> str:
    return html.escape(str(value or ""), quote=True)


def safe_filename(value: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in value).strip("_") or "usecase"


if __name__ == "__main__":
    main()
