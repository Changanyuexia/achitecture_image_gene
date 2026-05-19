#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


PROJECT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from typed_graph_validation import summarize_checks, validate_without_ground_truth  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate typed graph IR with a generic no-GT checklist.")
    parser.add_argument("ir_path", type=Path)
    parser.add_argument("--markdown-path", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    ir = json.loads(args.ir_path.read_text(encoding="utf-8"))
    markdown_text = args.markdown_path.read_text(encoding="utf-8") if args.markdown_path else ""
    checks = validate_without_ground_truth(ir, markdown_text)
    report = summarize_checks(checks)
    report["ir_path"] = str(args.ir_path)
    if args.markdown_path:
        report["markdown_path"] = str(args.markdown_path)
    out = args.out or args.ir_path.with_name("no_gt_validation.json")
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
