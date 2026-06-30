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

from graphviz_svg_postprocessor import validate_flowchart_svg_geometry  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate flowchart SVG edge/node geometry.")
    parser.add_argument("paths", type=Path, nargs="+", help="SVG files or directories containing SVG files.")
    parser.add_argument("--margin", type=float, default=3.0, help="Inset margin for node boxes; positive ignores border contact.")
    args = parser.parse_args()

    svg_paths = []
    for path in args.paths:
        if path.is_dir():
            svg_paths.extend(sorted(path.rglob("*.svg")))
        elif path.suffix.lower() == ".svg":
            svg_paths.append(path)
    results = [validate_svg(path, args.margin) for path in svg_paths]
    report = {
        "total": len(results),
        "failed": sum(1 for item in results if item["errors"]),
        "results": results,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["failed"]:
        raise SystemExit(1)


def validate_svg(path: Path, margin: float = 3.0) -> dict:
    svg_text = path.read_text(encoding="utf-8", errors="ignore")
    return {"path": str(path), "errors": validate_flowchart_svg_geometry(svg_text, margin=margin)}


if __name__ == "__main__":
    main()
