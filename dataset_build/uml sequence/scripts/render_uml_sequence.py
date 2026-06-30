#!/usr/bin/env python3
from __future__ import annotations

import argparse
import html
import json
import shutil
import subprocess
from pathlib import Path


WIDTH = 1500
HEIGHT = 760
FONT = "PingFang SC, Microsoft YaHei, sans-serif"

THEMES = [
    {"fill": "#D9E8FB", "text": "#0B5CAD"},
    {"fill": "#D5F5D1", "text": "#168038"},
    {"fill": "#FFE6CC", "text": "#D97900"},
    {"fill": "#EED7F7", "text": "#8E44AD"},
    {"fill": "#E8EEF7", "text": "#123D64"},
]


def main() -> None:
    parser = argparse.ArgumentParser(description="Render UML sequence diagrams with participant lifelines.")
    parser.add_argument("ir_path", type=Path)
    parser.add_argument("--out-dir", type=Path, default=Path("dataset_build/uml sequence/outputs"))
    parser.add_argument("--run-name", default="")
    args = parser.parse_args()

    ir = json.loads(args.ir_path.read_text(encoding="utf-8"))
    run_name = args.run_name or args.ir_path.stem
    out_dir = args.out_dir / run_name
    out_dir.mkdir(parents=True, exist_ok=True)
    output_base = safe_filename(Path(run_name).name)

    svg = render_sequence_svg(ir)
    svg_path = out_dir / f"{output_base}.svg"
    png_path = out_dir / f"{output_base}.png"
    svg_path.write_text(svg, encoding="utf-8")
    (out_dir / "sequence_ir.json").write_text(json.dumps(ir, ensure_ascii=False, indent=2), encoding="utf-8")

    rsvg = shutil.which("rsvg-convert") or ("/opt/homebrew/bin/rsvg-convert" if Path("/opt/homebrew/bin/rsvg-convert").exists() else "")
    if rsvg:
        subprocess.run([rsvg, str(svg_path), "-o", str(png_path)], check=True)

    print(json.dumps({"svg": str(svg_path), "png": str(png_path) if png_path.exists() else ""}, ensure_ascii=False, indent=2))


def render_sequence_svg(ir: dict) -> str:
    participants = [c for c in ir.get("containers", []) if c.get("kind") in {"swimlane", "participant", "module"}]
    if not participants:
        raise ValueError("sequence IR must contain participant containers")

    nodes = {node.get("id"): node for node in ir.get("nodes", [])}
    lane_by_container = {c.get("id"): index for index, c in enumerate(participants)}
    messages = collect_messages(ir, nodes, lane_by_container)

    width = max(WIDTH, 220 + len(participants) * 190)
    top_y = 54
    header_w = 142
    header_h = 46
    lifeline_top = top_y + header_h
    row_gap = 50
    message_start_y = lifeline_top + 36
    bottom_y = message_start_y + max(8, len(messages)) * row_gap + 58
    height = max(HEIGHT, bottom_y + 36)
    left = 120
    right = width - 120
    gap = (right - left) / max(1, len(participants) - 1)
    x_by_container = {
        participant.get("id"): left + index * gap
        for index, participant in enumerate(participants)
    }

    parts = [svg_header(width, height, ir.get("title") or "模块交互时序图")]
    parts.append(f'<rect x="0" y="36" width="{width}" height="{height - 36}" fill="#ffffff"/>')

    for index, participant in enumerate(participants):
        x = x_by_container[participant.get("id")]
        theme = THEMES[index % len(THEMES)]
        header_x = x - header_w / 2
        parts.append(
            f'<rect x="{header_x}" y="{top_y}" width="{header_w}" height="{header_h}" '
            f'fill="{theme["fill"]}" stroke="#333333" stroke-width="1.2"/>'
        )
        parts.append(
            f'<text x="{x}" y="{top_y + 29}" text-anchor="middle" font-size="13" '
            f'font-family="{FONT}" font-weight="700" fill="{theme["text"]}">{esc(participant.get("label", ""))}</text>'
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
        label = label if len(label) <= 18 else label[:17] + "..."
        parts.append(
            f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" '
            f'stroke="#111111" stroke-width="1.25"{dash_attr} marker-end="url(#arrow-black-sequence)"/>'
        )
        if label:
            parts.append(
                f'<text x="{(x1 + x2) / 2}" y="{y - 8}" text-anchor="middle" font-size="12" '
                f'font-family="{FONT}" fill="#111111">{esc(label)}</text>'
            )

    parts.append("</svg>")
    return "\n".join(parts)


def collect_messages(ir: dict, nodes: dict, lane_by_container: dict) -> list[dict]:
    messages: list[dict] = []
    for edge in ir.get("edges", []):
        source_node = nodes.get(edge.get("source"), {})
        target_node = nodes.get(edge.get("target"), {})
        source_container = source_node.get("container") or edge.get("source_container")
        target_container = target_node.get("container") or edge.get("target_container")
        if source_container not in lane_by_container or target_container not in lane_by_container:
            continue
        if source_container == target_container:
            continue
        messages.append({**edge, "source_container": source_container, "target_container": target_container})
    return messages


def svg_header(width: int, height: int, title: str) -> str:
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        "<defs>",
        '<marker id="arrow-black-sequence" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L0,6 L7,3 z" fill="#111111"/></marker>',
        "</defs>",
        '<rect x="0" y="0" width="100%" height="100%" fill="#ffffff"/>',
        f'<text x="{width / 2}" y="28" text-anchor="middle" font-size="22" font-weight="700" font-family="{FONT}" fill="#111111">{esc(title)}</text>',
    ])


def esc(value: object) -> str:
    return html.escape(str(value or ""), quote=True)


def safe_filename(value: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in value).strip("_") or "sequence"


if __name__ == "__main__":
    main()
