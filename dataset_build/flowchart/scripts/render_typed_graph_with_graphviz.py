#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess


def main() -> None:
    parser = argparse.ArgumentParser(description="Render typed graph IR with Graphviz DOT.")
    parser.add_argument("ir_path", type=Path)
    parser.add_argument("--out-dir", type=Path, default=Path("dataset_build/flowchart/outputs/graphviz_rendered"))
    parser.add_argument("--run-name", default="")
    args = parser.parse_args()

    ir = json.loads(args.ir_path.read_text(encoding="utf-8"))
    run_dir = args.out_dir / (args.run_name or args.ir_path.parent.name)
    run_dir.mkdir(parents=True, exist_ok=True)
    dot_text = typed_ir_to_dot(ir)
    dot_path = run_dir / "diagram.dot"
    svg_path = run_dir / "diagram.svg"
    png_path = run_dir / "diagram.png"
    dot_path.write_text(dot_text, encoding="utf-8")
    dot_bin = shutil.which("dot")
    if not dot_bin:
        raise SystemExit("Graphviz dot is not installed")
    subprocess.run([dot_bin, "-Tsvg", str(dot_path), "-o", str(svg_path)], check=True)
    subprocess.run([dot_bin, "-Tpng", str(dot_path), "-o", str(png_path)], check=True)
    print(json.dumps({"dot": str(dot_path), "svg": str(svg_path), "png": str(png_path)}, ensure_ascii=False, indent=2))


def typed_ir_to_dot(ir: dict) -> str:
    nodes = ir.get("nodes", [])
    edges = ir.get("edges", [])
    lines = [
        "digraph G {",
        '  graph [rankdir=TB, bgcolor="white", splines=ortho, nodesep=0.55, ranksep=0.72, pad=0.25];',
        '  node [fontname="Arial", fontsize=12, margin="0.08,0.06", color="#666666"];',
        '  edge [fontname="Arial", fontsize=10, color="#333333", arrowsize=0.8];',
    ]
    for node in nodes:
        node_id = quote_id(node.get("id", ""))
        label = escape_label(node.get("label", node.get("id", "")))
        attrs = node_attrs(node)
        lines.append(f"  {node_id} [label=\"{label}\", {attrs}];")
    for edge in edges:
        source = quote_id(edge.get("source", ""))
        target = quote_id(edge.get("target", ""))
        label = escape_label(edge.get("label", ""))
        attrs = edge_attrs(edge, label)
        lines.append(f"  {source} -> {target} [{attrs}];")
    # Light rank hints for common branch/merge flowcharts. These are structural,
    # not example-specific labels.
    branch_targets = [edge.get("target") for edge in edges if edge.get("kind") == "branch"]
    if len(branch_targets) > 1:
        lines.append("  { rank=same; " + " ".join(quote_id(item) for item in branch_targets) + " }")
    lines.append("}")
    return "\n".join(lines)


def node_attrs(node: dict) -> str:
    kind = node.get("kind") or node.get("semantic_type") or "process"
    visual_hint = node.get("visual_hint", "")
    if kind == "start":
        return 'shape=ellipse, style="filled", fillcolor="#f5f5f5"'
    if kind == "end":
        return 'shape=ellipse, style="filled", fillcolor="#f5f5f5"'
    if kind == "decision":
        return 'shape=diamond, style="filled", fillcolor="#fff2cc", color="#d6b656"'
    if kind == "output":
        return 'shape=ellipse, style="filled", fillcolor="#f8cecc", color="#b85450"'
    if visual_hint in {"data_store", "database", "cylinder"} or kind == "data_store":
        return 'shape=cylinder, style="filled", fillcolor="#d5e8d4", color="#82b366"'
    return 'shape=box, style="rounded,filled", fillcolor="#d9e8fb", color="#6c8ebf"'


def edge_attrs(edge: dict, label: str) -> str:
    attrs = []
    if label:
        attrs.append(f'label="{label}"')
    if edge.get("kind") == "feedback":
        attrs.extend(['style="dashed"', 'color="#9c27b0"'])
    return ", ".join(attrs) if attrs else 'label=""'


def quote_id(value: str) -> str:
    safe = str(value).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{safe}"'


def escape_label(value: str) -> str:
    return str(value).replace("\\", "\\\\").replace('"', '\\"')


if __name__ == "__main__":
    main()
