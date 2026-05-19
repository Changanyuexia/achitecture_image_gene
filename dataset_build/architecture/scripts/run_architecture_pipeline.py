#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET


PROJECT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = PROJECT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
SCRIPTS_DIR = PROJECT_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from architecture_pipeline import (  # noqa: E402
    align_architecture_to_markdown_skeleton,
    build_architecture_extraction_prompt,
    build_architecture_json_repair_prompt,
    build_json_retry_prompt,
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
from openrouter_client import chat_completion, extract_text_content  # noqa: E402
from render_drawio_xml_to_svg import render_drawio_xml_to_svg  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Run technical document -> Qwen architecture JSON -> validation -> draw.io XML.")
    parser.add_argument("markdown_path", type=Path)
    parser.add_argument("--diagram-type", default="总体架构图")
    parser.add_argument("--model", default="qwen/qwen3.6-27b")
    parser.add_argument("--max-tokens", type=int, default=12000)
    parser.add_argument("--env-file", type=Path, default=REPO_ROOT / ".env.openrouter")
    parser.add_argument("--out-dir", type=Path, default=PROJECT_DIR / "outputs" / "single")
    parser.add_argument("--run-name", default="")
    parser.add_argument("--ground-truth", type=Path, default=None)
    parser.add_argument("--diagram-name", default="")
    parser.add_argument("--template-mode", choices=["shape", "none"], default="none")
    parser.add_argument("--repair-rounds", type=int, default=2)
    parser.add_argument("--json-retry-rounds", type=int, default=2)
    parser.add_argument(
        "--no-ground-truth-output",
        action="store_true",
        default=True,
        help="Deprecated compatibility flag. Ground truth is never used to overwrite model output in this cleaned pipeline.",
    )
    args = parser.parse_args()

    load_env_file(args.env_file)

    markdown_text = args.markdown_path.read_text(encoding="utf-8")
    run_dir = args.out_dir / (args.run_name or args.markdown_path.stem)
    run_dir.mkdir(parents=True, exist_ok=True)

    template_context = None
    if args.ground_truth and args.diagram_name and args.template_mode != "none":
        template_context = load_ground_truth_prompt_context(args.ground_truth, args.diagram_name, mode=args.template_mode)

    prompt = build_architecture_extraction_prompt(
        markdown_text,
        diagram_type_hint=args.diagram_type,
        template_context=template_context,
    )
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
        response_text,
        prompt,
        args.model,
        args.max_tokens,
        args.json_retry_rounds,
        run_dir,
    )
    repaired = prepare_architecture_for_validation(qwen_json, markdown_text, args.diagram_type)
    validation = build_structure_validation(qwen_json, repaired, markdown_text, args.model, args.markdown_path, args.diagram_type, parse_errors)
    repair_history = []
    for round_index in range(args.repair_rounds):
        blocking_errors = collect_blocking_structure_errors(validation)
        if not blocking_errors:
            break
        repair_prompt = build_architecture_json_repair_prompt(
            markdown_text,
            repaired,
            blocking_errors,
            diagram_type_hint=args.diagram_type,
        )
        repair_response = chat_completion(
            model=args.model,
            messages=[{"role": "user", "content": repair_prompt}],
            temperature=0.0,
            max_tokens=args.max_tokens,
            response_format={"type": "json_object"},
        )
        repair_text = extract_text_content(repair_response)
        (run_dir / f"repair_round_{round_index + 1}_prompt.txt").write_text(repair_prompt, encoding="utf-8")
        (run_dir / f"repair_round_{round_index + 1}_response_raw.json").write_text(
            json.dumps(repair_response, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        (run_dir / f"repair_round_{round_index + 1}_response_text.txt").write_text(repair_text, encoding="utf-8")
        try:
            candidate_json = parse_json_from_model_output(repair_text)
        except Exception as exc:
            repair_history.append({"round": round_index + 1, "parse_error": str(exc), "blocking_errors": blocking_errors})
            break
        candidate = prepare_architecture_for_validation(candidate_json, markdown_text, args.diagram_type)
        candidate_validation = build_structure_validation(
            candidate_json,
            candidate,
            markdown_text,
            args.model,
            args.markdown_path,
            args.diagram_type,
            parse_errors,
        )
        repair_history.append(
            {
                "round": round_index + 1,
                "blocking_errors": blocking_errors,
                "remaining_errors": collect_blocking_structure_errors(candidate_validation),
            }
        )
        repaired = candidate
        qwen_json = candidate_json
        validation = candidate_validation
    validation["repair_history"] = repair_history
    if args.ground_truth and args.diagram_name:
        validation["ground_truth"] = {
            "path": str(args.ground_truth),
            "diagram_name": args.diagram_name,
            "alignment_mode": "validation_only",
            "template_mode": args.template_mode,
            "output_mode": "model_output",
        }

    xml_text = format_xml(generate_drawio_xml_from_architecture_json(repaired))
    xml_errors = validate_drawio_xml(xml_text)
    layout_errors = validate_drawio_layout(xml_text)
    content_errors = validate_drawio_content_against_architecture(xml_text, repaired)
    svg_text = render_drawio_xml_to_svg(xml_text)
    validation["xml_errors"] = xml_errors
    validation["layout_errors"] = layout_errors
    validation["content_errors"] = content_errors
    validation["passed"] = not any(
        validation[key]
        for key in [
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
    )

    (run_dir / "qwen_raw_architecture.json").write_text(json.dumps(qwen_json, ensure_ascii=False, indent=2), encoding="utf-8")
    (run_dir / "source_map.json").write_text(json.dumps(extract_architecture_source_map(markdown_text), ensure_ascii=False, indent=2), encoding="utf-8")
    (run_dir / "rule_based_reference.json").write_text(
        json.dumps(extract_architecture_rule_based(markdown_text, diagram_type=args.diagram_type), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (run_dir / "architecture.json").write_text(json.dumps(repaired, ensure_ascii=False, indent=2), encoding="utf-8")
    (run_dir / "diagram.xml").write_text(xml_text, encoding="utf-8")
    (run_dir / "diagram.svg").write_text(svg_text, encoding="utf-8")
    rsvg_convert = shutil.which("rsvg-convert") or ("/opt/homebrew/bin/rsvg-convert" if Path("/opt/homebrew/bin/rsvg-convert").exists() else "")
    if rsvg_convert:
        subprocess.run([rsvg_convert, str(run_dir / "diagram.svg"), "-o", str(run_dir / "diagram.png")], check=True)
    (run_dir / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2), encoding="utf-8")
    write_named_artifact_aliases(run_dir, run_dir.name)

    print(json.dumps({"run_dir": str(run_dir), **validation}, ensure_ascii=False, indent=2))


def prepare_architecture_for_validation(data: dict, markdown_text: str, diagram_type: str) -> dict:
    normalized = normalize_architecture_json(data)
    aligned = align_architecture_to_markdown_skeleton(normalized, markdown_text)
    repaired = repair_architecture_json(aligned)
    repaired = align_architecture_to_markdown_skeleton(repaired, markdown_text)
    repaired["diagram_type"] = diagram_type
    return repaired


def build_structure_validation(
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
        "markdown_path": str(markdown_path),
        "diagram_type": diagram_type,
        "parse_errors": parse_errors,
        "schema_errors": validate_architecture_output_keys(raw_json),
        "structure_errors": validate_architecture_json(repaired),
        "semantic_errors": validate_architecture_semantics(repaired),
        "grounding_errors": validate_architecture_against_markdown(repaired, markdown_text),
        "extraction_gaps": detect_architecture_extraction_gaps(markdown_text, repaired),
    }


def parse_or_retry_json(
    response_text: str,
    original_prompt: str,
    model: str,
    max_tokens: int,
    retry_rounds: int,
    run_dir: Path,
) -> tuple[dict, list[str]]:
    parse_errors: list[str] = []
    current_text = response_text
    current_prompt = original_prompt
    for round_index in range(retry_rounds + 1):
        try:
            return parse_json_from_model_output(current_text), parse_errors
        except Exception as exc:
            parse_errors.append(f"json_parse_round_{round_index + 1}:{exc}")
            if round_index >= retry_rounds:
                raise
            retry_prompt = build_json_retry_prompt(current_prompt, current_text, str(exc))
            retry_response = chat_completion(
                model=model,
                messages=[{"role": "user", "content": retry_prompt}],
                temperature=0.0,
                max_tokens=max_tokens,
                response_format={"type": "json_object"},
            )
            current_text = extract_text_content(retry_response)
            current_prompt = retry_prompt
            (run_dir / f"json_retry_round_{round_index + 1}_prompt.txt").write_text(retry_prompt, encoding="utf-8")
            (run_dir / f"json_retry_round_{round_index + 1}_response_raw.json").write_text(
                json.dumps(retry_response, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            (run_dir / f"json_retry_round_{round_index + 1}_response_text.txt").write_text(current_text, encoding="utf-8")
    raise ValueError("unreachable_json_retry_state")


def collect_blocking_structure_errors(validation: dict) -> dict[str, list]:
    blocking = {}
    for key in ["schema_errors", "structure_errors", "semantic_errors", "grounding_errors", "extraction_gaps"]:
        values = validation.get(key, [])
        if not values:
            continue
        if key == "semantic_errors":
            duplicate_values = [value for value in values if "duplicates_" in str(value)]
            if duplicate_values:
                blocking[key] = duplicate_values
        elif key in {"structure_errors", "schema_errors"}:
            blocking[key] = values
        elif key == "grounding_errors":
            repairable_grounding = [
                value
                for value in values
                if any(marker in str(value) for marker in ["unexpected_items", "missing_items", "under_extracted"])
            ]
            if repairable_grounding:
                blocking[key] = repairable_grounding
    return blocking


def load_env_file(path: Path) -> None:
    if not path.exists():
        return
    import os

    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def write_named_artifact_aliases(run_dir: Path, artifact_name: str) -> None:
    safe_name = sanitize_filename(artifact_name)
    aliases = {
        "architecture.json": f"{safe_name}.json",
        "diagram.xml": f"{safe_name}.xml",
        "diagram.svg": f"{safe_name}.svg",
        "diagram.png": f"{safe_name}.png",
        "validation.json": f"{safe_name}_validation.json",
    }
    for source_name, target_name in aliases.items():
        source = run_dir / source_name
        if source.exists():
            shutil.copyfile(source, run_dir / target_name)


def sanitize_filename(value: str) -> str:
    import re

    cleaned = re.sub(r"[\\/:*?\"<>|]", "_", value.strip())
    cleaned = re.sub(r"\s+", "", cleaned)
    return cleaned or "diagram"


def format_xml(xml_text: str) -> str:
    root = ET.fromstring(xml_text)
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="unicode")


def load_ground_truth_architecture(path: Path, diagram_name: str) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    diagram = next((item for item in payload["diagrams"] if item["name"] == diagram_name), None)
    if diagram is None:
        raise ValueError(f"diagram_not_found_in_ground_truth:{diagram_name}")
    layers = _ground_truth_diagram_to_layers(diagram)
    if not layers:
        raise ValueError(f"ground_truth_diagram_has_no_supported_structure:{diagram_name}")
    return {
        "title": diagram_name,
        "diagram_type": diagram.get("diagram_type", diagram_name),
        "orientation": "vertical_layers",
        "layout": {
            "layer_order": [layer["name"] for layer in layers],
            "show_right_banner": diagram_name == "总体架构图",
            "right_banner_text": "智能化、服务化、网络化、数字化" if diagram_name == "总体架构图" else "",
            "side_labels": list(diagram.get("side_labels", [])),
            "cross_layer_labels": list(diagram.get("cross_layer_labels", [])),
        },
        "layers": layers,
    }


def load_ground_truth_prompt_context(path: Path, diagram_name: str, mode: str = "full") -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    diagram = next((item for item in payload["diagrams"] if item["name"] == diagram_name), None)
    if diagram is None:
        raise ValueError(f"diagram_not_found_in_ground_truth:{diagram_name}")
    layers = _ground_truth_diagram_to_layers(diagram)
    context = {
        "diagram_name": diagram_name,
        "diagram_type": diagram.get("diagram_type", diagram_name),
        "layout_type": diagram.get("layout_type", ""),
        "required_label_levels": diagram.get("required_label_levels", []),
        "top_labels": [layer["name"] for layer in layers],
        "side_labels": list(diagram.get("side_labels", [])),
        "cross_layer_labels": list(diagram.get("cross_layer_labels", [])),
        "hierarchy": [
            {
                "name": layer["name"],
                "sections": [
                    {
                        "title": section["title"],
                        "items": section.get("items", []),
                    }
                    for section in layer.get("sections", [])
                ],
            }
            for layer in layers
        ],
    }
    if mode == "shape":
        context["top_labels"] = []
        context["side_labels"] = []
        context["cross_layer_labels"] = []
        context["hierarchy"] = [
            {
                "top_index": index + 1,
                "section_count": len(layer.get("sections", [])),
                "item_counts": [len(section.get("items", [])) for section in layer.get("sections", [])],
            }
            for index, layer in enumerate(layers)
        ]
    return context


def _ground_truth_diagram_to_layers(diagram: dict) -> list[dict]:
    layers = []
    if "layers" in diagram:
        raw_layers = [
            {
                "name": layer["name"],
                "role": layer.get("role", "generic"),
                "sections": [
                    {
                        "title": section["title"],
                        "items": list(section.get("items", [])),
                    }
                    for section in layer.get("sections", [])
                ],
            }
            for layer in diagram["layers"]
        ]
    elif "systems" in diagram:
        raw_layers = [
            {
                "name": system["name"],
                "role": "system",
                "sections": [
                    {
                        "title": module["name"],
                        "items": list(module.get("functions", [])),
                    }
                    for module in system.get("modules", [])
                ],
            }
            for system in diagram["systems"]
        ]
    elif "domains" in diagram:
        raw_layers = [
            {
                "name": domain["name"],
                "role": "data_domain",
                "sections": [
                    {
                        "title": section["title"],
                        "items": list(section.get("items", [])),
                    }
                    for section in domain.get("sections", [])
                ],
            }
            for domain in diagram["domains"]
        ]
    else:
        raw_layers = []

    for layer in raw_layers:
        sections = []
        for section in layer.get("sections", []):
            items = list(section.get("items", []))
            sections.append(
                {
                    "title": section["title"],
                    "description": "",
                    "section_type": "module" if items else "container",
                    "items": items,
                }
            )
        if sections:
            layers.append(
                {
                    "name": layer["name"],
                    "description": "",
                    "layer_type": layer.get("role", "generic"),
                    "sections": sections,
                }
            )
    return layers


if __name__ == "__main__":
    main()
