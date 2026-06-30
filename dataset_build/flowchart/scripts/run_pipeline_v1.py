#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
import sys


PROJECT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from pipeline_v1_runner import run_stage2


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run flowchart pipeline v1 stage II from typed graph IR.")
    parser.add_argument("--dry-run-input", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, default=PROJECT_DIR / "outputs" / "pipeline_v1")
    parser.add_argument("--run-name", default="")
    parser.add_argument("--require-graphviz", action="store_true")
    parser.add_argument("--log-level", choices=("DEBUG", "INFO", "WARNING", "ERROR"), default="INFO")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    logging.basicConfig(level=getattr(logging, args.log_level), format="%(levelname)s:%(name)s:%(message)s")

    if not args.dry_run_input.exists():
        sys.stderr.write(f"dry-run input not found: {args.dry_run_input}\n")
        raise SystemExit(1)

    report = run_stage2(
        args.dry_run_input,
        args.out_dir,
        run_name=args.run_name,
        require_graphviz=args.require_graphviz,
    )
    sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
