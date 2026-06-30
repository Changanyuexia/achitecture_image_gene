#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys


DATASET_DIR = Path(__file__).resolve().parents[2]
WORKSPACE_DIR = Path(__file__).resolve().parents[3]
DATA_DIR = DATASET_DIR / "uml sequence" / "data" / "mock_stress_ir"
OUT_DIR = DATASET_DIR / "uml sequence" / "outputs" / "safety_check" / "mock_stress"
SEQUENCE_RENDERER = DATASET_DIR / "uml sequence" / "scripts" / "render_uml_sequence.py"


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    results = []
    for index in range(1, 11):
        name = f"sequence_{index:02d}_case"
        ir = make_ir(index)
        ir_path = DATA_DIR / f"{name}.json"
        ir_path.write_text(json.dumps(ir, ensure_ascii=False, indent=2), encoding="utf-8")
        cmd = [
            sys.executable,
            str(SEQUENCE_RENDERER),
            str(ir_path),
            "--out-dir",
            str(OUT_DIR),
            "--run-name",
            name,
        ]
        proc = subprocess.run(cmd, cwd=str(WORKSPACE_DIR), text=True, capture_output=True)
        svg_path = OUT_DIR / name / f"{name}.svg"
        png_path = OUT_DIR / name / f"{name}.png"
        check = validate_sequence_svg(svg_path, expected_messages=len(ir["edges"]), expected_participants=len(ir["containers"]))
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
    participant_count = 4 + index % 4
    containers = [
        {"id": f"p{i}", "label": label_for(i), "kind": "swimlane", "theme": ["blue", "green", "orange", "purple"][i % 4]}
        for i in range(participant_count)
    ]
    nodes = [{"id": f"n{i}", "label": f"步骤{i}", "kind": "process", "container": f"p{i % participant_count}"} for i in range(participant_count * 3)]
    edges = []
    for i in range(8 + index):
        source_lane = i % participant_count
        if i % 5 == 4:
            target_lane = (source_lane - 1) % participant_count
            kind = "feedback"
            label = f"返回消息{i}"
        else:
            target_lane = (source_lane + 1) % participant_count
            kind = "flow"
            label = f"调用消息{i}"
        edges.append({
            "id": f"e{i}",
            "source": f"n{source_lane}",
            "target": f"n{target_lane}",
            "kind": kind,
            "label": label,
        })
    return {
        "schema_version": "architecture_flowchart_ir/v1",
        "diagram_type": "UML Sequence / 模块交互时序图",
        "title": f"Mock 模块交互时序图 {index:02d}",
        "containers": containers,
        "nodes": nodes,
        "edges": edges,
    }


def label_for(index: int) -> str:
    labels = ["用户", "智能决策引擎", "任务规划层", "MCP 协议栈", "嵌入式系统", "日志服务", "监控平台"]
    return labels[index] if index < len(labels) else f"参与方{index}"


def validate_sequence_svg(svg_path: Path, expected_messages: int, expected_participants: int) -> dict:
    errors = []
    if not svg_path.exists():
        return {"errors": ["missing_svg"]}
    text = svg_path.read_text(encoding="utf-8")
    lifeline_count = text.count('stroke="#333333" stroke-width="1.1" stroke-dasharray="6 5"')
    if lifeline_count < expected_participants:
        errors.append("too_few_lifelines")
    if text.count("marker-end=\"url(#arrow-black-sequence)\"") < expected_messages:
        errors.append("too_few_message_arrows")
    if "NaN" in text or "None" in text:
        errors.append("invalid_coordinate_text")
    return {"errors": errors}


if __name__ == "__main__":
    main()
