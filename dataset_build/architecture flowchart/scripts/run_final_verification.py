#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_ROOT = ROOT / "outputs" / "final"
RENDERER = ROOT / "scripts" / "render_architecture_flowchart_template.py"
PHYSICAL_RENDERER = ROOT / "scripts" / "render_physical_deployment.py"
VALIDATOR = ROOT / "scripts" / "validate_svg_geometry.py"
MOCK_RUNNER = ROOT / "scripts" / "run_mock_render_stress.py"


FINAL_CASES = [
    {
        "id": "01_swimlane",
        "title": "图11 跨职能泳道流程示意图",
        "renderer": RENDERER,
        "input": ROOT / "data" / "跨职能泳道流程图" / "跨职能泳道流程图_hybrid_ir.json",
    },
    {
        "id": "02_dfd",
        "title": "图22 数据流程（DFD）示意图",
        "renderer": RENDERER,
        "input": ROOT / "data" / "数据流程DFD图" / "数据流程DFD图_manual_ir.json",
    },
    {
        "id": "03_physical_deployment",
        "title": "图26 物理部署架构示意图",
        "renderer": PHYSICAL_RENDERER,
        "input": ROOT / "data" / "物理部署架构示意图" / "物理部署架构示意图_manual_ir.json",
    },
    {
        "id": "04_compound",
        "title": "Compound / 模块分组流程图能力示例",
        "renderer": RENDERER,
        "input": ROOT / "data" / "mock_stress_ir_v2" / "compound_03_case.json",
    },
]


def main() -> None:
    parser = argparse.ArgumentParser(description="Render and validate final architecture-flowchart deliverables.")
    parser.add_argument("--clean", action="store_true", help="remove outputs/final before rendering")
    parser.add_argument("--regression", action="store_true", help="also run 30 architecture mock cases and 3 physical-deployment mock cases")
    args = parser.parse_args()

    if args.clean and OUTPUT_ROOT.exists():
        shutil.rmtree(OUTPUT_ROOT)
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)

    compile_scripts()
    final_summary = run_final_cases()
    regression_summary = run_regression() if args.regression else None
    report = {
        "final_cases": final_summary,
        "regression": regression_summary,
    }
    (OUTPUT_ROOT / "verification_summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    write_markdown_report(report)

    failures = [
        item for item in final_summary
        if item["errors"] != 0 or item["warnings"] != 0
    ]
    if regression_summary:
        if regression_summary["architecture_mock"]["errors"] != 0 or regression_summary["architecture_mock"]["warnings"] != 0 or regression_summary["architecture_mock"]["severe"] != 0:
            failures.append({"case": "architecture_mock_regression"})
        if regression_summary["physical_mock"]["errors"] != 0 or regression_summary["physical_mock"]["warnings"] != 0:
            failures.append({"case": "physical_mock_regression"})

    print(json.dumps(report, ensure_ascii=False, indent=2))
    if failures:
        raise SystemExit(1)


def compile_scripts() -> None:
    run([
        sys.executable,
        "-m",
        "py_compile",
        str(RENDERER),
        str(PHYSICAL_RENDERER),
        str(VALIDATOR),
    ])


def run_final_cases() -> list[dict]:
    summary: list[dict] = []
    for case in FINAL_CASES:
        case_dir = OUTPUT_ROOT / case["id"]
        case_dir.mkdir(parents=True, exist_ok=True)
        if case["renderer"] == PHYSICAL_RENDERER:
            run([
                sys.executable,
                str(case["renderer"]),
                str(case["input"]),
                "--out-dir",
                str(OUTPUT_ROOT),
                "--run-name",
                case["id"],
            ])
        else:
            run([
                sys.executable,
                str(case["renderer"]),
                str(case["input"]),
                "--out-dir",
                str(OUTPUT_ROOT),
                "--run-name",
                case["id"],
            ])
        svg = case_dir / f"{case['id']}.svg"
        png = case_dir / f"{case['id']}.png"
        geometry = case_dir / "geometry_check.json"
        run([sys.executable, str(VALIDATOR), str(svg), "--out", str(geometry)])
        check = json.loads(geometry.read_text(encoding="utf-8"))
        summary.append({
            "case": case["id"],
            "title": case["title"],
            "input": str(case["input"]),
            "svg": str(svg),
            "png": str(png),
            "passed": check["passed"],
            "errors": len(check.get("errors", [])),
            "warnings": len(check.get("warnings", [])),
            "warning_codes": sorted({item.get("code") for item in check.get("warnings", [])}),
        })
    return summary


def run_regression() -> dict:
    run([sys.executable, str(MOCK_RUNNER)])
    mock_summary_path = ROOT / "outputs" / "safety_check" / "summary.json"
    mock_summary = json.loads(mock_summary_path.read_text(encoding="utf-8"))
    architecture_mock = {
        "cases": len(mock_summary),
        "errors": sum(item.get("errors", 0) for item in mock_summary),
        "warnings": sum(item.get("warnings", 0) for item in mock_summary),
        "severe": sum(item.get("severe", 0) for item in mock_summary),
    }

    physical_root = ROOT / "outputs" / "physical_mock_check"
    if physical_root.exists():
        shutil.rmtree(physical_root)
    physical_root.mkdir(parents=True, exist_ok=True)
    physical_items = []
    for input_path in sorted((ROOT / "data" / "physical_deployment_mock").glob("*.json")):
        run_name = input_path.stem
        run([
            sys.executable,
            str(PHYSICAL_RENDERER),
            str(input_path),
            "--out-dir",
            str(physical_root),
            "--run-name",
            run_name,
        ])
        geometry = physical_root / run_name / "geometry_check.json"
        run([
            sys.executable,
            str(VALIDATOR),
            str(physical_root / run_name / f"{run_name}.svg"),
            "--out",
            str(geometry),
        ])
        check = json.loads(geometry.read_text(encoding="utf-8"))
        physical_items.append({
            "case": run_name,
            "errors": len(check.get("errors", [])),
            "warnings": len(check.get("warnings", [])),
        })
    physical_mock = {
        "cases": len(physical_items),
        "errors": sum(item["errors"] for item in physical_items),
        "warnings": sum(item["warnings"] for item in physical_items),
    }
    return {
        "architecture_mock": architecture_mock,
        "physical_mock": physical_mock,
    }


def write_markdown_report(report: dict) -> None:
    lines = ["# Final Verification Report", ""]
    lines.append("## Final Cases")
    for item in report["final_cases"]:
        lines.append(f"- {item['case']} - {item['title']}: errors={item['errors']}, warnings={item['warnings']}")
        lines.append(f"  - PNG: `{item['png']}`")
        lines.append(f"  - SVG: `{item['svg']}`")
    if report["regression"]:
        lines.append("")
        lines.append("## Regression")
        arch = report["regression"]["architecture_mock"]
        phys = report["regression"]["physical_mock"]
        lines.append(f"- 30 architecture mock cases: errors={arch['errors']}, warnings={arch['warnings']}, severe={arch['severe']}")
        lines.append(f"- 3 physical-deployment mock cases: errors={phys['errors']}, warnings={phys['warnings']}")
    (OUTPUT_ROOT / "verification_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


if __name__ == "__main__":
    main()
