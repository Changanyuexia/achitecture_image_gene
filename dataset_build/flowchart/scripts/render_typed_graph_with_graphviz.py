#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from pipeline_v1_runner import run_stage2  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compatibility wrapper: render typed graph IR through flowchart pipeline v1.",
    )
    parser.add_argument("ir_path", type=Path)
    parser.add_argument("--out-dir", type=Path, default=Path("dataset_build/flowchart/outputs/graphviz_rendered"))
    parser.add_argument("--run-name", default="")
    parser.add_argument("--require-graphviz", action="store_true")
    args = parser.parse_args()

    report = run_stage2(
        args.ir_path,
        args.out_dir,
        run_name=args.run_name or args.ir_path.parent.name,
        require_graphviz=args.require_graphviz,
    )
    stage_dir = args.out_dir / (args.run_name or args.ir_path.parent.name) / "stage2" / "graphviz"
    output = {
        "dot": str(stage_dir / "diagram.dot") if (stage_dir / "diagram.dot").exists() else "",
        "svg": str(stage_dir / "diagram.svg") if (stage_dir / "diagram.svg").exists() else "",
        "png": str(stage_dir / "diagram.png") if (stage_dir / "diagram.png").exists() else "",
        "report": report,
    }
    sys.stdout.write(json.dumps(output, ensure_ascii=False, indent=2) + "\n")
    if not report.get("passed"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
