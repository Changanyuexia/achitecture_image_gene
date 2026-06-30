#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys


PROJECT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
IR_DIR = PROJECT_DIR / "data" / "two_stage_acceptance_ir"
OUT_DIR = PROJECT_DIR / "outputs" / "safety_check" / "two_stage_acceptance_stage2"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cases = sorted(IR_DIR.glob("*.json"))
    if not cases:
        raise SystemExit(f"no acceptance IR found: {IR_DIR}")

    results = []
    for ir_path in cases:
        name = ir_path.stem
        cmd = [
            sys.executable,
            str(PROJECT_DIR / "scripts" / "run_pipeline_v1.py"),
            "--dry-run-input",
            str(ir_path),
            "--out-dir",
            str(OUT_DIR),
            "--run-name",
            name,
            "--require-graphviz",
        ]
        run = subprocess.run(cmd, cwd=str(REPO_ROOT), text=True, capture_output=True)
        stage_dir = OUT_DIR / name / "stage2" / "graphviz"
        render_report = read_json(stage_dir / "render_report.json")
        validation = read_json(stage_dir / "validation.json")
        svg_path = stage_dir / "diagram.svg"
        png_path = stage_dir / "diagram.png"
        results.append(
            {
                "name": name,
                "returncode": run.returncode,
                "passed": run.returncode == 0 and render_report.get("passed", False) and svg_path.exists() and png_path.exists(),
                "svg": str(svg_path),
                "png": str(png_path),
                "render_report": render_report,
                "validation": validation,
                "stderr": run.stderr[-1000:],
            }
        )

    summary = {
        "total": len(results),
        "passed": sum(1 for item in results if item["passed"]),
        "failed": [item["name"] for item in results if not item["passed"]],
        "results": results,
    }
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"summary": str(OUT_DIR / "summary.json"), "total": summary["total"], "failed": summary["failed"]}, ensure_ascii=False, indent=2))
    if summary["failed"]:
        raise SystemExit(1)


def read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
