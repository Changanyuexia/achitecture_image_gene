#!/usr/bin/env python3
"""架构图 pipeline v2：泛化、健壮、模块化的端到端入口。

相对旧 `run_architecture_pipeline.py` 的差异：

1. **泛化**：领域词由 architecture/profiles/<name>.json 加载（默认 generic，无业务词），
   通过 --domain-profile 或 env BAGUWEN_ARCH_DOMAIN_PROFILE 切换。
2. **可扩展渲染**：用 RendererRegistry 取代硬编码 if/elif；
   --renderer-strategy registry|legacy 控制，默认 registry。
3. **布局规整化**（CLAUDE.md §7.5）：normalize_items_for_layout 在 repair 之后执行；
   产物 validation.json 中包含 layout_actions / layout_warnings。
4. **网络健壮**：openrouter_client 已升级带 timeout / retry / 指数 backoff，本脚本不再裸调。
5. **可观测**：全程 logging.getLogger(__name__)，不再 print。
6. **可离线测试**：--dry-run-input <existing_arch.json> 跳过 LLM，直接走 regularizer + render。
7. **不动 3390 行单文件**：复用 architecture_pipeline.py / run_architecture_pipeline.py 中
   既有公开函数，仅旁路注入新模块。
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = PROJECT_DIR / "src"
SCRIPTS_DIR = PROJECT_DIR / "scripts"
for path in (SRC_DIR, SCRIPTS_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from architecture_pipeline import (  # noqa: E402
    build_architecture_extraction_prompt,
    build_architecture_json_repair_prompt,
    detect_architecture_extraction_gaps,
    extract_architecture_rule_based,
    extract_architecture_source_map,
    generate_drawio_xml_from_architecture_json,
    normalize_architecture_json,
    parse_json_from_model_output,
    repair_architecture_json,
    validate_architecture_against_markdown,
    validate_architecture_json,
    validate_architecture_output_keys,
    validate_architecture_semantics,
    validate_drawio_content_against_architecture,
    validate_drawio_layout,
    validate_drawio_xml,
)
from layout_regularizer import normalize_items_for_layout  # noqa: E402
from openrouter_client import chat_completion, extract_text_content  # noqa: E402
from profiles_loader import load_profile  # noqa: E402
from render_drawio_xml_to_svg import render_drawio_xml_to_svg  # noqa: E402
from xml_renderer_registry import RendererRegistry, build_default_registry  # noqa: E402
from run_architecture_pipeline import (  # noqa: E402
    collect_blocking_structure_errors,
    format_xml,
    load_env_file,
    parse_or_retry_json,
    sanitize_filename,
    write_named_artifact_aliases,
)

logger = logging.getLogger("architecture_pipeline_v2")


def main() -> int:
    parser = argparse.ArgumentParser(description="Architecture pipeline v2 (generalized, robust).")
    parser.add_argument("markdown_path", type=Path, nargs="?", help="技术文档 MD；--dry-run-input 时可省。")
    parser.add_argument("--diagram-type", default="总体架构图")
    parser.add_argument("--model", default="qwen/qwen3.6-27b")
    parser.add_argument("--max-tokens", type=int, default=12000)
    parser.add_argument("--env-file", type=Path, default=REPO_ROOT / ".env.openrouter")
    parser.add_argument("--out-dir", type=Path, default=PROJECT_DIR / "outputs" / "v2_smoke")
    parser.add_argument("--run-name", default="")
    parser.add_argument("--repair-rounds", type=int, default=2)
    parser.add_argument("--json-retry-rounds", type=int, default=2)
    parser.add_argument("--domain-profile", default=None, help="profile 名（如 generic / military / gov_cloud）；未提供时读 env BAGUWEN_ARCH_DOMAIN_PROFILE 或默认 generic。")
    parser.add_argument("--renderer-strategy", choices=["registry", "legacy"], default="registry")
    parser.add_argument("--alignment-strategy", choices=["mode", "median", "none"], default="mode")
    parser.add_argument("--no-prefer-even", action="store_true", help="关闭 奇数->偶数 调整。")
    parser.add_argument("--no-layout-regularize", action="store_true", help="完全跳过 layout regularizer。")
    parser.add_argument("--dry-run-input", type=Path, default=None, help="跳过 LLM，从已有 architecture.json 跑后续步骤。")
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    if args.dry_run_input is None and args.markdown_path is None:
        parser.error("markdown_path is required unless --dry-run-input is provided")

    profile = load_profile(args.domain_profile)
    logger.info("loaded_domain_profile name=%s hints=%d palette=%d", profile.profile_name, len(profile.layer_name_hints), len(profile.layer_style_palette))

    registry = build_default_registry() if args.renderer_strategy == "registry" else None
    if registry is not None:
        logger.info("renderer_registry_strategy diagram_types=%s", registry.registered_diagram_types())

    run_name = args.run_name or (args.dry_run_input.stem if args.dry_run_input else args.markdown_path.stem)
    run_dir = args.out_dir / run_name
    run_dir.mkdir(parents=True, exist_ok=True)

    if args.dry_run_input is not None:
        result = run_dry(args, registry, profile, run_dir)
    else:
        load_env_file(args.env_file)
        result = run_live(args, registry, profile, run_dir)

    logger.info("pipeline_v2_done run_dir=%s passed=%s", run_dir, result.get("passed"))
    # 仅打印 JSON 摘要到 stdout（便于 jq 处理）；详细日志走 logging。
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("passed") else 1


def run_live(args, registry: RendererRegistry | None, profile, run_dir: Path) -> dict:
    markdown_text = args.markdown_path.read_text(encoding="utf-8")
    prompt = build_architecture_extraction_prompt(markdown_text, diagram_type_hint=args.diagram_type, template_context=None)

    response = chat_completion(
        model=args.model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.0,
        max_tokens=args.max_tokens,
        response_format={"type": "json_object"},
    )
    response_text = extract_text_content(response)

    (run_dir / "input.md").write_text(markdown_text, encoding="utf-8")
    (run_dir / "request_prompt.txt").write_text(prompt, encoding="utf-8")
    (run_dir / "qwen_response_raw.json").write_text(json.dumps(response, ensure_ascii=False, indent=2), encoding="utf-8")
    (run_dir / "qwen_response_text.txt").write_text(response_text, encoding="utf-8")

    qwen_json, parse_errors = parse_or_retry_json(
        response_text, prompt, args.model, args.max_tokens, args.json_retry_rounds, run_dir
    )

    repaired = _prepare_v2(qwen_json, args.diagram_type)
    validation = _build_v2_validation(qwen_json, repaired, markdown_text, args.model, args.markdown_path, args.diagram_type, parse_errors)

    repaired, validation = _run_repair_loop(
        args,
        markdown_text,
        repaired,
        qwen_json,
        validation,
        run_dir,
    )

    repaired, layout_report = _apply_layout_regularization(args, repaired)
    validation["layout_actions"] = layout_report.get("actions", [])
    validation["layout_warnings"] = layout_report.get("warnings", [])

    xml_text, xml_errors, layout_errors, content_errors, svg_text = _render_and_validate(
        args, registry, repaired
    )
    validation["xml_errors"] = xml_errors
    validation["layout_errors"] = layout_errors
    validation["content_errors"] = content_errors
    validation["passed"] = _is_passing(validation)

    _write_artifacts(
        run_dir,
        repaired=repaired,
        qwen_json=qwen_json,
        markdown_text=markdown_text,
        diagram_type=args.diagram_type,
        xml_text=xml_text,
        svg_text=svg_text,
        validation=validation,
    )

    return {"run_dir": str(run_dir), **validation}


def run_dry(args, registry: RendererRegistry | None, profile, run_dir: Path) -> dict:
    logger.info("dry_run_input path=%s", args.dry_run_input)
    qwen_json = json.loads(args.dry_run_input.read_text(encoding="utf-8"))
    repaired = _prepare_v2(qwen_json, args.diagram_type)

    markdown_text = ""
    if args.markdown_path is not None and args.markdown_path.exists():
        markdown_text = args.markdown_path.read_text(encoding="utf-8")

    validation = _build_v2_validation(
        qwen_json, repaired, markdown_text, args.model, args.markdown_path or args.dry_run_input, args.diagram_type, parse_errors=[]
    )

    repaired, layout_report = _apply_layout_regularization(args, repaired)
    validation["layout_actions"] = layout_report.get("actions", [])
    validation["layout_warnings"] = layout_report.get("warnings", [])

    xml_text, xml_errors, layout_errors, content_errors, svg_text = _render_and_validate(
        args, registry, repaired
    )
    validation["xml_errors"] = xml_errors
    validation["layout_errors"] = layout_errors
    validation["content_errors"] = content_errors
    validation["passed"] = _is_passing(validation)

    _write_artifacts(
        run_dir,
        repaired=repaired,
        qwen_json=qwen_json,
        markdown_text=markdown_text,
        diagram_type=args.diagram_type,
        xml_text=xml_text,
        svg_text=svg_text,
        validation=validation,
    )

    return {"run_dir": str(run_dir), "mode": "dry_run", **validation}


def _prepare_v2(data: dict, diagram_type: str) -> dict:
    """v2 不调 align_architecture_to_markdown_skeleton（避免规则解析隐性 GT 稀释 LLM 信号）。"""
    normalized = normalize_architecture_json(data)
    repaired = repair_architecture_json(normalized)
    repaired["diagram_type"] = diagram_type
    return repaired


def _build_v2_validation(
    raw_json: dict,
    repaired: dict,
    markdown_text: str,
    model: str,
    markdown_path: Path,
    diagram_type: str,
    parse_errors: list[str],
) -> dict:
    return {
        "model": model,
        "markdown_path": str(markdown_path) if markdown_path else "",
        "diagram_type": diagram_type,
        "parse_errors": parse_errors,
        "schema_errors": validate_architecture_output_keys(raw_json),
        "structure_errors": validate_architecture_json(repaired),
        "semantic_errors": validate_architecture_semantics(repaired),
        "grounding_errors": validate_architecture_against_markdown(repaired, markdown_text) if markdown_text else [],
        "extraction_gaps": detect_architecture_extraction_gaps(markdown_text, repaired) if markdown_text else [],
    }


def _run_repair_loop(args, markdown_text, repaired, qwen_json, validation, run_dir):
    repair_history: list[dict] = []
    for round_index in range(args.repair_rounds):
        blocking = collect_blocking_structure_errors(validation)
        if not blocking:
            break
        prompt = build_architecture_json_repair_prompt(markdown_text, repaired, blocking, diagram_type_hint=args.diagram_type)
        response = chat_completion(
            model=args.model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            max_tokens=args.max_tokens,
            response_format={"type": "json_object"},
        )
        response_text = extract_text_content(response)
        (run_dir / f"repair_round_{round_index + 1}_prompt.txt").write_text(prompt, encoding="utf-8")
        (run_dir / f"repair_round_{round_index + 1}_response_raw.json").write_text(json.dumps(response, ensure_ascii=False, indent=2), encoding="utf-8")
        (run_dir / f"repair_round_{round_index + 1}_response_text.txt").write_text(response_text, encoding="utf-8")
        try:
            candidate_json = parse_json_from_model_output(response_text)
        except Exception as exc:
            repair_history.append({"round": round_index + 1, "parse_error": str(exc)})
            break
        candidate = _prepare_v2(candidate_json, args.diagram_type)
        candidate_validation = _build_v2_validation(
            candidate_json, candidate, markdown_text, args.model, args.markdown_path, args.diagram_type, validation.get("parse_errors", [])
        )
        repair_history.append({
            "round": round_index + 1,
            "blocking_errors": blocking,
            "remaining_errors": collect_blocking_structure_errors(candidate_validation),
        })
        repaired = candidate
        qwen_json = candidate_json
        validation = candidate_validation
    validation["repair_history"] = repair_history
    return repaired, validation


def _apply_layout_regularization(args, architecture: dict) -> tuple[dict, dict]:
    if args.no_layout_regularize:
        return architecture, {"actions": [], "warnings": [], "summary": {"skipped": True}}
    report: dict = {}
    new_arch = normalize_items_for_layout(
        architecture,
        prefer_even=not args.no_prefer_even,
        alignment_strategy=args.alignment_strategy,
        report=report,
    )
    return new_arch, report


def _render_and_validate(args, registry: RendererRegistry | None, architecture: dict):
    if args.renderer_strategy == "registry" and registry is not None:
        raw_xml = registry.render(architecture)
    else:
        raw_xml = generate_drawio_xml_from_architecture_json(architecture)
    xml_text = format_xml(raw_xml)
    xml_errors = validate_drawio_xml(xml_text)
    layout_errors = validate_drawio_layout(xml_text)
    content_errors = validate_drawio_content_against_architecture(xml_text, architecture)
    svg_text = render_drawio_xml_to_svg(xml_text)
    return xml_text, xml_errors, layout_errors, content_errors, svg_text


def _is_passing(validation: dict) -> bool:
    blocking_keys = [
        "parse_errors",
        "schema_errors",
        "structure_errors",
        "semantic_errors",
        "grounding_errors",
        "extraction_gaps",
        "xml_errors",
        "layout_errors",
        "content_errors",
    ]
    return not any(validation.get(key) for key in blocking_keys)


def _write_artifacts(run_dir: Path, *, repaired, qwen_json, markdown_text, diagram_type, xml_text, svg_text, validation):
    (run_dir / "architecture.json").write_text(json.dumps(repaired, ensure_ascii=False, indent=2), encoding="utf-8")
    (run_dir / "qwen_raw_architecture.json").write_text(json.dumps(qwen_json, ensure_ascii=False, indent=2), encoding="utf-8")
    if markdown_text:
        (run_dir / "source_map.json").write_text(json.dumps(extract_architecture_source_map(markdown_text), ensure_ascii=False, indent=2), encoding="utf-8")
        (run_dir / "rule_based_reference.json").write_text(
            json.dumps(extract_architecture_rule_based(markdown_text, diagram_type=diagram_type), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    (run_dir / "diagram.xml").write_text(xml_text, encoding="utf-8")
    (run_dir / "diagram.svg").write_text(svg_text, encoding="utf-8")
    rsvg_convert = shutil.which("rsvg-convert") or ("/opt/homebrew/bin/rsvg-convert" if Path("/opt/homebrew/bin/rsvg-convert").exists() else "")
    if rsvg_convert:
        try:
            subprocess.run([rsvg_convert, str(run_dir / "diagram.svg"), "-o", str(run_dir / "diagram.png")], check=True)
        except subprocess.CalledProcessError as exc:
            logger.warning("png_export_failed reason=%s", exc)
    (run_dir / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2), encoding="utf-8")
    write_named_artifact_aliases(run_dir, sanitize_filename(run_dir.name))


if __name__ == "__main__":
    sys.exit(main())
