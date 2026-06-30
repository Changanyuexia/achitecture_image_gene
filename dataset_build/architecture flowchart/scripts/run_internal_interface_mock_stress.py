#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
RENDERER = ROOT / "scripts" / "render_internal_interface_topology.py"
VALIDATOR = ROOT / "scripts" / "validate_svg_geometry.py"
DATA_ROOT = ROOT / "data" / "mock_internal_interface_ir"
OUT_ROOT = ROOT / "outputs" / "safety_check" / "internal_interface_mock_stress"


def main() -> None:
    DATA_ROOT.mkdir(parents=True, exist_ok=True)
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    summary: list[dict] = []
    for index in range(1, 101):
        ir = build_case(index)
        ir_path = DATA_ROOT / f"internal_interface_{index:03d}.json"
        ir_path.write_text(json.dumps(ir, ensure_ascii=False, indent=2), encoding="utf-8")
        run_name = f"internal_interface_mock_stress/case_{index:03d}"
        rendered = subprocess.run(
            [sys.executable, str(RENDERER), str(ir_path), "--out-dir", str(ROOT / "outputs" / "safety_check"), "--run-name", run_name],
            check=True,
            capture_output=True,
            text=True,
        )
        render_result = json.loads(rendered.stdout)
        svg_path = Path(render_result["svg"])
        if not svg_path.is_absolute():
            svg_path = Path.cwd() / svg_path
        check_path = svg_path.parent / "geometry_check.json"
        subprocess.run([sys.executable, str(VALIDATOR), str(svg_path), "--out", str(check_path)], check=False, capture_output=True, text=True)
        check = json.loads(check_path.read_text(encoding="utf-8"))
        warnings = check.get("warnings", [])
        errors = check.get("errors", [])
        summary.append({
            "case": index,
            "png": render_result.get("png", ""),
            "errors": len(errors),
            "warnings": len(warnings),
            "codes": sorted({item.get("code") for item in errors + warnings}),
        })
    summary_path = OUT_ROOT / "summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    failing = [item for item in summary if item["errors"] or item["warnings"]]
    print(json.dumps({"summary": str(summary_path), "total": len(summary), "failing": failing[:20]}, ensure_ascii=False, indent=2))
    if failing:
        raise SystemExit(1)


def build_case(index: int) -> dict:
    n_upstream = 2
    include_direct_entry_to_hub = index % 3 != 0
    include_result = index % 5 != 0
    nodes = [
        node("external", "外部环境", "external"),
        node("entry", f"数据接入模块{index % 4 + 1}", "process"),
        node("hub", f"核心处理模块{index % 5 + 1}", "process"),
        node("side", f"资源管理模块{index % 3 + 1}", "process"),
        node("report", f"报告输出模块{index % 6 + 1}", "process"),
    ]
    for num in range(1, n_upstream + 1):
        nodes.append(node(f"up{num}", f"建模服务{num}", "process"))
    if include_result:
        nodes.append(node("result", f"结果分析模块{index % 7 + 1}", "process"))

    edges = [
        edge("external", "entry"),
        edge("entry", "up1"),
        edge("hub", "report"),
        edge("hub", "side"),
        edge("report", "side"),
    ]
    if include_direct_entry_to_hub:
        edges.append(edge("entry", "hub"))
    for num in range(1, n_upstream + 1):
        edges.append(edge(f"up{num}", "hub"))
        if index % (num + 2) == 0:
            edges.append(edge(f"up{num}", "side"))
    if n_upstream >= 2 and index % 4 == 0:
        edges.append(edge("up1", "up2"))
    if include_result:
        edges.extend([edge("hub", "result"), edge("result", "report")])
        if index % 6 == 0:
            edges.append(edge("result", "side"))
    if index % 10 == 0:
        edges.append(edge("report", "hub"))

    return {
        "schema_version": "architecture_flowchart_ir/v1",
        "diagram_type": "内部接口通信拓扑图",
        "layout_profile": "internal_interface",
        "title": f"Mock 内部接口通信拓扑图 {index:03d}",
        "system_label": "系统边界",
        "nodes": nodes,
        "edges": edges,
    }


def node(id_: str, label: str, kind: str) -> dict:
    return {"id": id_, "label": label, "kind": kind}


def edge(source: str, target: str) -> dict:
    return {"source": source, "target": target, "kind": "flow"}


if __name__ == "__main__":
    main()
