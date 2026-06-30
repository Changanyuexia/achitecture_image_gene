from __future__ import annotations

import json
import logging
import shutil
import subprocess
from pathlib import Path
from typing import Any

from flowchart_normalizer import normalize_typed_graph_ir
from graphviz_renderer_registry import RendererNotFoundError, get_graphviz_renderer
from graphviz_svg_postprocessor import postprocess_flowchart_svg_file, validate_flowchart_svg_geometry
from typed_graph_validation import summarize_checks, validate_without_ground_truth


logger = logging.getLogger(__name__)


def run_stage2(
    ir_path: Path,
    out_dir: Path,
    run_name: str = "",
    require_graphviz: bool = False,
) -> dict[str, Any]:
    """执行流程图阶段 II：typed graph IR -> DOT -> SVG/PNG。"""
    stage_dir = _stage_dir(out_dir, run_name)
    stage_dir.mkdir(parents=True, exist_ok=True)

    ir = json.loads(Path(ir_path).read_text(encoding="utf-8"))
    normalized = normalize_typed_graph_ir(ir)

    normalized_path = stage_dir / "typed_graph_ir.normalized.json"
    _write_json(normalized_path, normalized)

    checks = validate_without_ground_truth(normalized)
    validation = summarize_checks(checks)
    validation["checks"] = checks
    validation_path = stage_dir / "validation.json"
    _write_json(validation_path, validation)

    if not validation["passed"]:
        report = {
            "passed": False,
            "stage": "stage2",
            "graphviz_dir": "stage2/graphviz",
            "normalized_ir": "stage2/graphviz/typed_graph_ir.normalized.json",
            "validation": "stage2/graphviz/validation.json",
            "dot": None,
            "svg": None,
            "png": None,
            "graphviz_available": False,
            "skipped_reason": "validation failed",
            "error_count": validation["error_count"],
            "warning_count": validation["warning_count"],
        }
        _write_json(stage_dir / "render_report.json", report)
        return report

    try:
        renderer = get_graphviz_renderer(normalized)
    except RendererNotFoundError as exc:
        report = {
            "passed": False,
            "stage": "stage2",
            "graphviz_dir": "stage2/graphviz",
            "normalized_ir": "stage2/graphviz/typed_graph_ir.normalized.json",
            "validation": "stage2/graphviz/validation.json",
            "dot": None,
            "svg": None,
            "png": None,
            "graphviz_available": False,
            "skipped_reason": "renderer not found",
            "error": f"no Graphviz renderer: {exc}",
            "error_count": validation["error_count"],
            "warning_count": validation["warning_count"],
        }
        _write_json(stage_dir / "render_report.json", report)
        return report

    dot_text = renderer.render_dot(normalized)
    dot_path = stage_dir / "diagram.dot"
    dot_path.write_text(dot_text, encoding="utf-8")

    report = {
        "passed": True,
        "stage": "stage2",
        "graphviz_dir": "stage2/graphviz",
        "normalized_ir": "stage2/graphviz/typed_graph_ir.normalized.json",
        "validation": "stage2/graphviz/validation.json",
        "dot": "stage2/graphviz/diagram.dot",
        "svg": None,
        "png": None,
        "graphviz_available": False,
        "error_count": validation["error_count"],
        "warning_count": validation["warning_count"],
    }

    dot_bin = shutil.which("dot")
    if dot_bin is None:
        report["skipped_reason"] = "Graphviz dot is not installed"
        if require_graphviz:
            report["passed"] = False
            report["error"] = "Graphviz dot is not installed"
        _write_json(stage_dir / "render_report.json", report)
        return report

    report["graphviz_available"] = True
    _render_graphviz_outputs(dot_bin, dot_path, stage_dir, report, require_graphviz)
    _write_json(stage_dir / "render_report.json", report)
    return report


def _stage_dir(out_dir: Path, run_name: str) -> Path:
    base_dir = Path(out_dir) / run_name if run_name else Path(out_dir)
    return base_dir / "stage2" / "graphviz"


def _render_graphviz_outputs(
    dot_bin: str,
    dot_path: Path,
    stage_dir: Path,
    report: dict[str, Any],
    require_graphviz: bool,
) -> None:
    svg_path = stage_dir / "diagram.svg"
    result = subprocess.run(
        [dot_bin, "-Tsvg", str(dot_path), "-o", str(svg_path)],
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if result.returncode != 0:
        _record_graphviz_error(report, result.returncode, result.stdout, result.stderr, require_graphviz)
        logger.debug("Graphviz svg 渲染失败: returncode=%s", result.returncode)
        return
    postprocess_flowchart_svg_file(svg_path)
    report["svg"] = "stage2/graphviz/diagram.svg"
    geometry_errors = validate_flowchart_svg_geometry(svg_path.read_text(encoding="utf-8", errors="ignore"))
    report["geometry_error_count"] = len(geometry_errors)
    report["geometry_errors"] = geometry_errors
    if geometry_errors:
        report["passed"] = False
        report["error"] = "flowchart geometry validation failed"
        _write_json(stage_dir / "render_report.json", report)
        if require_graphviz:
            return

    png_path = stage_dir / "diagram.png"
    if _render_png_from_svg(svg_path, png_path):
        report["png"] = "stage2/graphviz/diagram.png"
        return
    report["passed"] = False
    report["error"] = "rsvg-convert is required to render PNG from postprocessed SVG"
    logger.debug("rsvg-convert 缺失，不能从后处理 SVG 生成 PNG")


def _render_png_from_svg(svg_path: Path, png_path: Path) -> bool:
    converter = shutil.which("rsvg-convert")
    if converter is None:
        converter = "/opt/homebrew/bin/rsvg-convert" if Path("/opt/homebrew/bin/rsvg-convert").exists() else ""
    if not converter:
        return False
    result = subprocess.run(
        [converter, str(svg_path), "-o", str(png_path)],
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return result.returncode == 0 and png_path.exists()

def _record_graphviz_error(
    report: dict[str, Any],
    returncode: int,
    stdout: str | None,
    stderr: str | None,
    require_graphviz: bool,
) -> None:
    report["error"] = "Graphviz render failed"
    report["graphviz_error"] = {
        "returncode": returncode,
        "stdout": stdout or "",
        "stderr": stderr or "",
    }
    if require_graphviz:
        report["passed"] = False


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
