#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import logging
import os
from pathlib import Path
import sys


PROJECT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = PROJECT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from stage1_v1_runner import run_stage1


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run flowchart pipeline v1 stage I from Markdown.")
    parser.add_argument("markdown_path", type=Path)
    parser.add_argument("--diagram-type", required=True)
    parser.add_argument("--model", default=os.environ.get("OPENROUTER_MODEL", "qwen/qwen3.6-27b"))
    parser.add_argument("--max-rounds", type=int, default=3)
    parser.add_argument("--max-tokens", type=int, default=4000)
    parser.add_argument("--env-file", type=Path, default=REPO_ROOT / ".env.openrouter")
    parser.add_argument("--out-dir", type=Path, default=PROJECT_DIR / "outputs" / "pipeline_v1")
    parser.add_argument("--run-name", default="")
    parser.add_argument("--log-level", choices=("DEBUG", "INFO", "WARNING", "ERROR"), default="INFO")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    logging.basicConfig(level=getattr(logging, args.log_level), format="%(levelname)s:%(name)s:%(message)s")
    load_env_file(args.env_file)

    if not args.markdown_path.exists():
        sys.stderr.write(f"markdown input not found: {args.markdown_path}\n")
        raise SystemExit(1)

    report = run_stage1(
        args.markdown_path,
        args.out_dir,
        diagram_type=args.diagram_type,
        model=args.model,
        run_name=args.run_name,
        max_rounds=args.max_rounds,
        max_tokens=args.max_tokens,
    )
    sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    if not report["passed"]:
        raise SystemExit(1)


def load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


if __name__ == "__main__":
    main()
