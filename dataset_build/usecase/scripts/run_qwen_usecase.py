#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any


PROJECT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
FLOWCHART_SRC_DIR = REPO_ROOT / "dataset_build" / "flowchart" / "src"
SCRIPTS_DIR = PROJECT_DIR / "scripts"
if str(FLOWCHART_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(FLOWCHART_SRC_DIR))
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from openrouter_client import chat_completion, extract_text_content  # noqa: E402
from render_usecase import render as render_usecase_svg, safe_filename  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Qwen MD -> use_case_ir -> validator -> SVG/PNG.")
    parser.add_argument("markdown_path", type=Path)
    parser.add_argument("--model", default="qwen/qwen3.6-27b")
    parser.add_argument("--env-file", type=Path, default=REPO_ROOT / ".env.openrouter")
    parser.add_argument("--out-dir", type=Path, default=PROJECT_DIR / "outputs" / "qwen")
    parser.add_argument("--run-name", default="")
    parser.add_argument("--max-rounds", type=int, default=2)
    parser.add_argument("--max-tokens", type=int, default=8000)
    parser.add_argument("--keep-extraction-summary", action="store_true")
    args = parser.parse_args()

    load_env_file(args.env_file)
    raw_markdown = args.markdown_path.read_text(encoding="utf-8")
    markdown_text = raw_markdown if args.keep_extraction_summary else strip_extraction_summary(raw_markdown)
    run_dir = args.out_dir / (args.run_name or args.markdown_path.stem)
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "input.raw.md").write_text(raw_markdown, encoding="utf-8")
    (run_dir / "input.qwen.md").write_text(markdown_text, encoding="utf-8")

    prompt = build_prompt(markdown_text)
    current_ir: dict[str, Any] | None = None
    validation: dict[str, Any] = {}
    for round_index in range(1, args.max_rounds + 1):
        round_dir = run_dir / f"round_{round_index}"
        round_dir.mkdir(parents=True, exist_ok=True)
        (round_dir / "prompt.txt").write_text(prompt, encoding="utf-8")
        response = chat_completion(
            model=args.model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            max_tokens=args.max_tokens,
            response_format={"type": "json_object"},
        )
        response_text = extract_text_content(response)
        (round_dir / "qwen_response_raw.json").write_text(json.dumps(response, ensure_ascii=False, indent=2), encoding="utf-8")
        (round_dir / "qwen_response_text.txt").write_text(response_text, encoding="utf-8")
        current_ir = parse_json(response_text)
        validation = summarize_checks(validate_usecase_ir(current_ir, markdown_text))
        (round_dir / "usecase_ir.json").write_text(json.dumps(current_ir, ensure_ascii=False, indent=2), encoding="utf-8")
        (round_dir / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2), encoding="utf-8")
        if validation["passed"]:
            break
        prompt = build_repair_prompt(markdown_text, current_ir, validation)

    if current_ir is None:
        raise RuntimeError("Qwen did not produce IR")

    final_dir = run_dir / "final"
    final_dir.mkdir(parents=True, exist_ok=True)
    normalized_ir = normalize_usecase_ir(current_ir)
    final_checks = summarize_checks(validate_usecase_ir(normalized_ir, markdown_text))
    (final_dir / "usecase_ir.json").write_text(json.dumps(normalized_ir, ensure_ascii=False, indent=2), encoding="utf-8")
    (final_dir / "validation.json").write_text(json.dumps(final_checks, ensure_ascii=False, indent=2), encoding="utf-8")

    output_base = safe_filename(args.run_name or normalized_ir.get("title") or args.markdown_path.stem)
    svg_path = final_dir / f"{output_base}.svg"
    png_path = final_dir / f"{output_base}.png"
    svg_path.write_text(render_usecase_svg(normalized_ir), encoding="utf-8")
    render_png(svg_path, png_path)

    summary = {
        "run_dir": str(run_dir),
        "ir": str(final_dir / "usecase_ir.json"),
        "validation": str(final_dir / "validation.json"),
        "svg": str(svg_path),
        "png": str(png_path) if png_path.exists() else "",
        "passed": final_checks["passed"],
        "error_count": final_checks["error_count"],
        "warning_count": final_checks["warning_count"],
    }
    (run_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def build_prompt(markdown_text: str) -> str:
    return f"""你是技术文档到 UML 用例图 IR 的抽取器。请只根据输入 MD 抽取 use_case_ir/v1 JSON。

严禁使用图片、参考答案、外部模板或 prompt 之外的业务字段。不要输出 Markdown，不要输出解释，只输出 JSON object。

schema:
{{
  "schema_version": "use_case_ir/v1",
  "diagram_type": "uml_usecase",
  "title": "图标题",
  "system": {{"id": "stable_snake_id", "label": "系统边界名称"}},
  "actors": [
    {{"id": "stable_snake_id", "label": "角色名称", "side": "left", "evidence": "MD 原文证据"}}
  ],
  "use_cases": [
    {{"id": "stable_snake_id", "label": "用例短名称", "group": "system_id", "evidence": "MD 原文证据"}}
  ],
  "relations": [
    {{"source": "actor_or_usecase_id", "target": "usecase_id", "kind": "association|include|extend|generalization", "label": "", "evidence": "MD 原文证据"}}
  ]
}}

抽取规则：
1. 系统边界优先来自“某某功能/某某系统/某某模块”的图面主题，例如“数据抽取功能”“数据集管理功能”。
2. 用户、管理员、操作员、外部系统等使用者抽为 actors；没有明确角色时可抽默认“用户”，但 evidence 必须来自“用户可以/为用户提供/操作人员”等原文。
3. 功能表中的“功能名称”通常是 use case；原始说明中的明确子操作也可作为 include 子用例。
4. actor 使用功能时抽 association；不要把 association 当成流程顺序。
5. “A 包括/支持/提供/包含 B/C/D”抽 A -> B/C/D 的 include。
6. “可选、扩展、异常、条件触发”抽 extend。
7. 不要抽流程步骤里的细碎参数配置为 use case，例如“选择编码格式、确认字段名”这类属于用例内部步骤。
8. 如果一个父用例包含一组短操作，例如“预览、新增、编辑、删除和查询”，子用例 label 必须保持原文短操作词：预览/新增/编辑/删除/查询；不要自行补成“预览数据集/新增数据集”。
9. 每个 node/relation 必须有 evidence，且 evidence 必须是 MD 原文短句。
10. relations 的 source/target 必须引用 actors/use_cases 里的 id，不能引用 system id。
11. 同一对端点同一种关系只保留一条；如果两个方向语义相同，不要生成反向重复边。

输入 MD：
```md
{markdown_text}
```
"""


def build_repair_prompt(markdown_text: str, current_ir: dict[str, Any], validation: dict[str, Any]) -> str:
    return f"""你是 UML 用例图 IR 修复器。请只根据 MD 原文、当前 JSON 和 validator checklist 修复 use_case_ir/v1。

不要新增 MD 没有证据的业务用例。只输出修复后的 JSON object。

MD:
```md
{markdown_text}
```

当前 JSON:
```json
{json.dumps(current_ir, ensure_ascii=False, indent=2)}
```

validator checklist:
```json
{json.dumps(validation, ensure_ascii=False, indent=2)}
```
"""


def validate_usecase_ir(ir: dict[str, Any], markdown_text: str) -> list[dict[str, str]]:
    checks: list[dict[str, str]] = []
    if ir.get("schema_version") != "use_case_ir/v1":
        checks.append(error("schema_version", "schema_version must be use_case_ir/v1"))
    system = ir.get("system")
    if not isinstance(system, dict) or not system.get("id") or not system.get("label"):
        checks.append(error("system", "system.id and system.label are required"))
    actors = ir.get("actors")
    use_cases = ir.get("use_cases")
    relations = ir.get("relations")
    if not isinstance(actors, list) or not actors:
        checks.append(error("actors", "at least one actor is required"))
    if not isinstance(use_cases, list) or not use_cases:
        checks.append(error("use_cases", "at least one use case is required"))
    if not isinstance(relations, list) or not relations:
        checks.append(error("relations", "at least one relation is required"))
        relations = []
    actors = actors if isinstance(actors, list) else []
    use_cases = use_cases if isinstance(use_cases, list) else []
    actor_ids = {str(actor.get("id")) for actor in actors if actor.get("id")}
    use_case_ids = {str(use_case.get("id")) for use_case in use_cases if use_case.get("id")}
    ids = actor_ids | use_case_ids
    if len(ids) != len(actor_ids) + len(use_case_ids):
        checks.append(error("duplicate_id", "actor/use_case ids must be unique"))

    for actor in actors:
        check_label_grounding(checks, "actor", actor, markdown_text)
    for use_case in use_cases:
        check_label_grounding(checks, "use_case", use_case, markdown_text)
        if system and use_case.get("group") and use_case.get("group") != system.get("id"):
            checks.append(warning("use_case_group", f"use case {use_case.get('id')} group differs from system.id"))

    seen_edges: set[tuple[str, str, str]] = set()
    for relation in relations:
        source = str(relation.get("source") or "")
        target = str(relation.get("target") or "")
        kind = str(relation.get("kind") or "")
        if source not in ids:
            checks.append(error("relation_source", f"relation source not found: {source}"))
        if target not in use_case_ids:
            checks.append(error("relation_target", f"relation target must be a use_case id: {target}"))
        if kind not in {"association", "include", "extend", "generalization"}:
            checks.append(error("relation_kind", f"unsupported relation kind: {kind}"))
        key = (source, target, kind)
        if key in seen_edges:
            checks.append(error("duplicate_relation", f"duplicate relation: {source}->{target}:{kind}"))
        seen_edges.add(key)
        evidence = str(relation.get("evidence") or relation.get("label") or "")
        if evidence and evidence not in markdown_text:
            checks.append(warning("relation_evidence", f"relation evidence is not an exact MD substring: {source}->{target}"))

    associated_targets = {str(relation.get("target")) for relation in relations if relation.get("kind") == "association"}
    root_use_cases = use_case_ids - {
        str(relation.get("target"))
        for relation in relations
        if relation.get("kind") in {"include", "extend", "generalization"}
    }
    for use_case_id in sorted(root_use_cases):
        if use_case_id not in associated_targets:
            checks.append(warning("unassociated_root_use_case", f"root use case has no actor association: {use_case_id}"))
    return checks


def normalize_usecase_ir(ir: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(ir)
    normalized["schema_version"] = "use_case_ir/v1"
    normalized["diagram_type"] = "uml_usecase"
    system = normalized.get("system") if isinstance(normalized.get("system"), dict) else {}
    system_id = str(system.get("id") or "system_boundary")
    normalized["system"] = {"id": system_id, "label": str(system.get("label") or "系统边界")}
    normalized["actors"] = dedupe_items(normalized.get("actors", []), default_side="left")
    use_cases = [compact_usecase_label(item) for item in dedupe_items(normalized.get("use_cases", []), group=system_id)]
    normalized["use_cases"] = use_cases
    actor_ids = {item["id"] for item in normalized["actors"]}
    use_case_ids = {item["id"] for item in use_cases}
    relations = []
    seen: set[tuple[str, str, str]] = set()
    for relation in normalized.get("relations", []):
        source = str(relation.get("source") or "")
        target = str(relation.get("target") or "")
        kind = str(relation.get("kind") or "association")
        if source not in actor_ids | use_case_ids or target not in use_case_ids or source == target:
            continue
        if kind not in {"association", "include", "extend", "generalization"}:
            kind = "association" if source in actor_ids else "include"
        key = (source, target, kind)
        if key in seen:
            continue
        seen.add(key)
        relations.append({**relation, "source": source, "target": target, "kind": kind})
    normalized["relations"] = relations
    return normalized


def dedupe_items(items: Any, **defaults: str) -> list[dict[str, Any]]:
    if not isinstance(items, list):
        return []
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        item_id = str(item.get("id") or slugify(item.get("label") or "item"))
        if not item_id or item_id in seen:
            continue
        seen.add(item_id)
        fixed = dict(item)
        fixed["id"] = item_id
        for key, value in defaults.items():
            fixed.setdefault(key, value)
        result.append(fixed)
    return result


def check_label_grounding(checks: list[dict[str, str]], scope: str, item: dict[str, Any], markdown_text: str) -> None:
    label = str(item.get("label") or "")
    if not label:
        checks.append(error(scope, f"{scope} label is required"))
        return
    if label not in markdown_text and label != "用户":
        checks.append(warning(f"{scope}_label", f"label is not an exact MD substring: {label}"))


def compact_usecase_label(item: dict[str, Any]) -> dict[str, Any]:
    fixed = dict(item)
    label = str(fixed.get("label") or "")
    evidence = str(fixed.get("evidence") or "")
    operation_prefixes = [
        "新增",
        "删除",
        "编辑",
        "查询",
        "预览",
        "修改",
        "导入",
        "导出",
        "分析",
        "处理",
        "检测",
        "校验",
    ]
    for operation in operation_prefixes:
        if label.startswith(operation) and label != operation and operation in evidence:
            fixed["label"] = operation
            return fixed
    return fixed


def summarize_checks(checks: list[dict[str, str]]) -> dict[str, Any]:
    errors = [check for check in checks if check.get("severity") == "error"]
    warnings = [check for check in checks if check.get("severity") == "warning"]
    return {
        "passed": not errors,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def error(code: str, message: str) -> dict[str, str]:
    return {"severity": "error", "code": code, "message": message}


def warning(code: str, message: str) -> dict[str, str]:
    return {"severity": "warning", "code": code, "message": message}


def strip_extraction_summary(markdown_text: str) -> str:
    return re.split(r"(?m)^##\s*抽取结果\s*$", markdown_text, maxsplit=1)[0].rstrip() + "\n"


def parse_json(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("{"):
        return json.loads(stripped)
    match = re.search(r"\{.*\}", stripped, flags=re.S)
    if not match:
        raise ValueError("No JSON object found in model response")
    return json.loads(match.group(0))


def render_png(svg_path: Path, png_path: Path) -> None:
    rsvg = shutil.which("rsvg-convert") or ("/opt/homebrew/bin/rsvg-convert" if Path("/opt/homebrew/bin/rsvg-convert").exists() else "")
    if rsvg:
        subprocess.run([rsvg, str(svg_path), "-o", str(png_path)], check=True)


def load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def slugify(value: object) -> str:
    text = str(value or "").strip().lower()
    text = re.sub(r"\W+", "_", text, flags=re.UNICODE).strip("_")
    return text or "item"


if __name__ == "__main__":
    main()
