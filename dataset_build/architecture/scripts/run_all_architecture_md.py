#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import xml.etree.ElementTree as ET


PROJECT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATA_DIR = PROJECT_DIR / "data"
DEFAULT_OUT_DIR = PROJECT_DIR / "outputs" / "architecture_tests"


def main() -> None:
    parser = argparse.ArgumentParser(description="Batch run every architecture markdown sample through the Qwen architecture pipeline.")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--model", default="qwen/qwen3.6-27b")
    parser.add_argument("--env-file", type=Path, default=REPO_ROOT / ".env.openrouter")
    parser.add_argument("--clean", action="store_true", help="Remove the output directory before running.")
    parser.add_argument("--per-case-timeout", type=int, default=240, help="Seconds before one markdown case is marked as timed out.")
    parser.add_argument("--resume", action="store_true", help="Skip cases that already have validation.json.")
    args = parser.parse_args()

    markdown_paths = sorted(
        path
        for path in args.data_dir.rglob("*.md")
        if not path.name.startswith(".") and path.name.lower() != "readme.md"
    )
    if not markdown_paths:
        raise SystemExit(f"No markdown files found under {args.data_dir}")

    if args.clean and args.out_dir.exists():
        shutil.rmtree(args.out_dir)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    summary: list[dict[str, object]] = []
    for markdown_path in markdown_paths:
        stem = markdown_path.stem
        diagram_type = infer_diagram_type(stem)
        run_dir = args.out_dir / stem
        validation_path = run_dir / "validation.json"
        if args.resume and validation_path.exists():
            validation = read_json(validation_path)
            summary.append(
                {
                    "name": stem,
                    "source_md": str(markdown_path),
                    "diagram_type": diagram_type,
                    "run_dir": str(run_dir),
                    "passed": bool(validation.get("passed")) if validation else False,
                    "page": read_drawio_page_size(run_dir / f"{stem}.xml"),
                    "png": str(run_dir / f"{stem}.png") if (run_dir / f"{stem}.png").exists() else "",
                    "stderr": "",
                    "returncode": 0,
                    "timed_out": False,
                    "skipped_existing": True,
                }
            )
            continue
        command = [
            sys.executable,
            str(PROJECT_DIR / "scripts" / "run_architecture_pipeline.py"),
            str(markdown_path),
            "--diagram-type",
            diagram_type,
            "--model",
            args.model,
            "--env-file",
            str(args.env_file),
            "--out-dir",
            str(args.out_dir),
            "--run-name",
            stem,
        ]
        timed_out = False
        try:
            result = run_command_with_timeout(command, args.per_case_timeout)
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            run_dir.mkdir(parents=True, exist_ok=True)
            stdout = exc.stdout or ""
            stderr = exc.stderr or ""
            if isinstance(stdout, bytes):
                stdout = stdout.decode("utf-8", errors="replace")
            if isinstance(stderr, bytes):
                stderr = stderr.decode("utf-8", errors="replace")
            (run_dir / "batch_error_stdout.txt").write_text(stdout, encoding="utf-8")
            (run_dir / "batch_error_stderr.txt").write_text(
                f"TIMEOUT after {args.per_case_timeout}s\n{stderr}",
                encoding="utf-8",
            )
            result = subprocess.CompletedProcess(command, 124, stdout, stderr)
        validation = read_json(validation_path)
        summary.append(
            {
                "name": stem,
                "source_md": str(markdown_path),
                "diagram_type": diagram_type,
                "run_dir": str(run_dir),
                "passed": bool(validation.get("passed")) if validation else False,
                "page": read_drawio_page_size(run_dir / f"{stem}.xml"),
                "png": str(run_dir / f"{stem}.png") if (run_dir / f"{stem}.png").exists() else "",
                "stderr": result.stderr.strip(),
                "returncode": result.returncode,
                "timed_out": timed_out,
            }
        )
        if result.returncode != 0:
            (run_dir / "batch_error_stdout.txt").write_text(result.stdout, encoding="utf-8")
            (run_dir / "batch_error_stderr.txt").write_text(result.stderr, encoding="utf-8")

    summary_path = args.out_dir / "summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"out_dir": str(args.out_dir), "total": len(summary), "summary": summary}, ensure_ascii=False, indent=2))


def infer_diagram_type(stem: str) -> str:
    if "总体架构" in stem:
        return "总体架构图"
    if "功能架构" in stem:
        return "功能架构图"
    if "技术架构" in stem:
        return "技术架构图"
    if "数据架构" in stem:
        return "数据架构图"
    if "部署" in stem or "物理" in stem:
        return "部署架构图"
    if "组成结构" in stem:
        return "树型组成结构图"
    return "架构图"


def read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def read_drawio_page_size(path: Path) -> dict[str, int]:
    if not path.exists():
        return {}
    root = ET.fromstring(path.read_text(encoding="utf-8"))
    graph_model = root.find("./diagram/mxGraphModel")
    if graph_model is None:
        return {}
    return {
        "width": int(float(graph_model.get("pageWidth", "0") or 0)),
        "height": int(float(graph_model.get("pageHeight", "0") or 0)),
    }


def run_command_with_timeout(command: list[str], timeout: int) -> subprocess.CompletedProcess[str]:
    process = subprocess.Popen(
        command,
        cwd=str(REPO_ROOT),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            stdout, stderr = process.communicate(timeout=8)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            stdout, stderr = process.communicate()
        raise subprocess.TimeoutExpired(command, timeout, output=stdout, stderr=stderr) from exc
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


if __name__ == "__main__":
    main()
