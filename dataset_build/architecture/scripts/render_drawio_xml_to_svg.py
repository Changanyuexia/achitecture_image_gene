#!/usr/bin/env python3
from __future__ import annotations

import argparse
import html
import xml.etree.ElementTree as ET
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Render a simple draw.io mxfile XML into SVG.")
    parser.add_argument("xml_path", type=Path)
    parser.add_argument("svg_path", type=Path)
    args = parser.parse_args()

    svg_text = render_drawio_xml_to_svg(args.xml_path.read_text(encoding="utf-8"))
    args.svg_path.write_text(svg_text, encoding="utf-8")


def render_drawio_xml_to_svg(xml_text: str) -> str:
    root = ET.fromstring(xml_text)
    graph_root = root.find("./diagram/mxGraphModel/root")
    if graph_root is None:
        raise ValueError("mxGraph root not found")

    shapes: list[dict[str, object]] = []
    edges: list[dict[str, object]] = []
    max_x = 0.0
    max_y = 0.0
    for cell in graph_root.findall("mxCell"):
        if cell.get("edge") == "1":
            geometry = cell.find("mxGeometry")
            if geometry is None:
                continue
            source = geometry.find("./mxPoint[@as='sourcePoint']")
            target = geometry.find("./mxPoint[@as='targetPoint']")
            if source is None or target is None:
                continue
            sx = float(source.get("x", "0"))
            sy = float(source.get("y", "0"))
            tx = float(target.get("x", "0"))
            ty = float(target.get("y", "0"))
            edges.append(
                {
                    "sx": sx,
                    "sy": sy,
                    "tx": tx,
                    "ty": ty,
                    "style": cell.get("style", ""),
                    "value": clean_drawio_value(cell.get("value", "") or ""),
                }
            )
            max_x = max(max_x, sx, tx)
            max_y = max(max_y, sy, ty)
            continue
        if cell.get("vertex") != "1":
            continue
        geometry = cell.find("mxGeometry")
        if geometry is None:
            continue
        x = float(geometry.get("x", "0"))
        y = float(geometry.get("y", "0"))
        width = float(geometry.get("width", "0"))
        height = float(geometry.get("height", "0"))
        style = cell.get("style", "")
        value = clean_drawio_value(cell.get("value", "") or "")
        shapes.append(
            {
                "x": x,
                "y": y,
                "width": width,
                "height": height,
                "style": style,
                "value": value,
            }
        )
        max_x = max(max_x, x + width)
        max_y = max(max_y, y + height)

    width = int(max_x + 40)
    height = int(max_y + 40)
    display_width = width
    display_height = height
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{display_width}" height="{display_height}" viewBox="0 0 {width} {height}" preserveAspectRatio="xMidYMid meet">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<defs><marker id="arrow" markerWidth="10" markerHeight="8" refX="9" refY="4" orient="auto" markerUnits="strokeWidth"><path d="M0,0 L10,4 L0,8 z" fill="#333"/></marker></defs>',
    ]

    background_shapes = [shape for shape in shapes if float(shape["width"]) * float(shape["height"]) >= 60000]
    foreground_shapes = [shape for shape in shapes if shape not in background_shapes]

    for shape in background_shapes:
        parts.extend(render_shape(shape))

    for edge in edges:
        sx = float(edge["sx"])
        sy = float(edge["sy"])
        tx = float(edge["tx"])
        ty = float(edge["ty"])
        stroke = parse_style(str(edge["style"])).get("strokeColor", "#333333")
        dash = ' stroke-dasharray="6 5"' if parse_style(str(edge["style"])).get("dashed") == "1" else ""
        parts.append(
            f'<line x1="{sx}" y1="{sy}" x2="{tx}" y2="{ty}" stroke="{stroke}" stroke-width="1.4"{dash} marker-end="url(#arrow)"/>'
        )
        value = str(edge["value"]).strip()
        if value:
            mx = (sx + tx) / 2
            my = (sy + ty) / 2 - 6
            safe_value = html.escape(value)
            parts.append(
                f'<text x="{mx}" y="{my}" text-anchor="middle" font-size="11" fill="#222">{safe_value}</text>'
            )

    for shape in foreground_shapes:
        parts.extend(render_shape(shape))

    parts.append("</svg>")
    return "".join(parts)


def render_shape(shape: dict[str, object]) -> list[str]:
    style = parse_style(str(shape["style"]))
    x = float(shape["x"])
    y = float(shape["y"])
    width = float(shape["width"])
    height = float(shape["height"])
    shape_name = style.get("shape", "")
    if shape_name == "singleArrow":
        fill = style.get("fillColor", "#ffd966")
        stroke = style.get("strokeColor", "#d6b656")
        stroke_width = style.get("strokeWidth", "1")
        points = [
            (x + width * 0.5, y),
            (x + width, y + height * 0.42),
            (x + width * 0.68, y + height * 0.42),
            (x + width * 0.68, y + height),
            (x + width * 0.32, y + height),
            (x + width * 0.32, y + height * 0.42),
            (x, y + height * 0.42),
        ]
        point_text = " ".join(f"{px},{py}" for px, py in points)
        return [f'<polygon points="{point_text}" fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"/>']
    if shape_name == "cylinder3d":
        return render_cylinder(shape, style)
    rx = 10 if style.get("rounded") == "1" else 0
    fill = style.get("fillColor", "#ffffff")
    stroke = style.get("strokeColor", "#666666")
    stroke_width = style.get("strokeWidth", "1")
    parts = [
        f'<rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{rx}" ry="{rx}" '
        f'fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"/>'
    ]
    value = str(shape["value"]).strip()
    if value:
        rotation = style.get("rotation")
        font_color = style.get("fontColor", "#222")
        if rotation == "270":
            cx = x + width / 2
            cy = y + height / 2
            safe_value = html.escape(value)
            parts.append(
                f'<text x="{cx}" y="{cy}" text-anchor="middle" dominant-baseline="middle" '
                f'font-size="12" fill="{font_color}" transform="rotate(-90 {cx} {cy})">{safe_value}</text>'
            )
        elif rotation == "90":
            cx = x + width / 2
            cy = y + height / 2
            safe_value = html.escape(value)
            parts.append(
                f'<text x="{cx}" y="{cy}" text-anchor="middle" dominant-baseline="middle" '
                f'font-size="14" fill="{font_color}" transform="rotate(90 {cx} {cy})">{safe_value}</text>'
            )
        else:
            parts.extend(render_text_box(value, x, y, width, height, font_color))
    return parts


def render_cylinder(shape: dict[str, object], style: dict[str, str]) -> list[str]:
    x = float(shape["x"])
    y = float(shape["y"])
    width = float(shape["width"])
    height = float(shape["height"])
    fill = style.get("fillColor", "#ffffff")
    stroke = style.get("strokeColor", "#666666")
    stroke_width = style.get("strokeWidth", "1")
    ellipse_h = min(22.0, height * 0.28)
    parts = [
        f'<path d="M{x},{y + ellipse_h / 2} '
        f'C{x},{y - ellipse_h / 6} {x + width},{y - ellipse_h / 6} {x + width},{y + ellipse_h / 2} '
        f'L{x + width},{y + height - ellipse_h / 2} '
        f'C{x + width},{y + height + ellipse_h / 6} {x},{y + height + ellipse_h / 6} {x},{y + height - ellipse_h / 2} Z" '
        f'fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"/>',
        f'<ellipse cx="{x + width / 2}" cy="{y + ellipse_h / 2}" rx="{width / 2}" ry="{ellipse_h / 2}" '
        f'fill="{fill}" stroke="{stroke}" stroke-width="{stroke_width}"/>',
    ]
    value = str(shape["value"]).strip()
    if value:
        parts.extend(render_text_box(value, x + 4, y + ellipse_h / 2, width - 8, height - ellipse_h / 2, style.get("fontColor", "#222")))
    return parts


def render_text_box(text: str, x: float, y: float, width: float, height: float, fill: str = "#222") -> list[str]:
    font_size = choose_font_size(text, width, height)
    lines = wrap_text(text, max(1, int((width - 12) // max(7, font_size * 0.9))))
    line_height = font_size + 4
    total_height = line_height * len(lines)
    start_y = y + (height - total_height) / 2 + font_size
    parts: list[str] = []
    for index, line in enumerate(lines):
        ty = start_y + index * line_height
        safe_line = html.escape(line)
        parts.append(
            f'<text x="{x + width / 2}" y="{ty}" text-anchor="middle" '
            f'dominant-baseline="middle" font-size="{font_size}" fill="{fill}">{safe_line}</text>'
        )
    return parts


def choose_font_size(text: str, width: float, height: float) -> int:
    for font_size in (12, 11, 10, 9):
        max_chars = max(1, int((width - 12) // max(7, font_size * 0.9)))
        lines = wrap_text(text, max_chars)
        if len(lines) * (font_size + 4) <= height - 4:
            return font_size
    return 9


def wrap_text(text: str, max_chars: int) -> list[str]:
    explicit_lines = text.splitlines() or [text]
    lines: list[str] = []
    for explicit_line in explicit_lines:
        if len(explicit_line) <= max_chars:
            lines.append(explicit_line)
            continue
        current = ""
        for char in explicit_line:
            current += char
            if len(current) >= max_chars:
                lines.append(current)
                current = ""
        if current:
            lines.append(current)
    return lines


def clean_drawio_value(value: str) -> str:
    text = html.unescape(value)
    text = text.replace("<br>", "\n").replace("<br/>", "\n").replace("<br />", "\n")
    import re

    text = re.sub(r"<[^>]+>", "", text)
    return text.strip()


def parse_style(style_text: str) -> dict[str, str]:
    style: dict[str, str] = {}
    for part in style_text.split(";"):
        if "=" not in part:
            continue
        key, value = part.split("=", 1)
        style[key] = value
    return style


if __name__ == "__main__":
    main()
