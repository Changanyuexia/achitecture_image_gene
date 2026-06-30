#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


PROJECT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = PROJECT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
SCRIPTS_DIR = PROJECT_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from openrouter_client import chat_completion, extract_text_content  # noqa: E402
from typed_graph_validation import summarize_checks, validate_without_ground_truth  # noqa: E402
from flowchart_normalizer import normalize_typed_graph_ir  # noqa: E402
from graphviz_renderer_registry import typed_ir_to_dot  # noqa: E402
from graphviz_svg_postprocessor import postprocess_flowchart_svg_file, validate_flowchart_svg_geometry  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Qwen extraction with deterministic validator feedback loop.")
    parser.add_argument("markdown_path", type=Path)
    parser.add_argument("--diagram-type", required=True)
    parser.add_argument("--model", default="qwen/qwen3.6-27b")
    parser.add_argument("--max-rounds", type=int, default=3)
    parser.add_argument("--env-file", type=Path, default=REPO_ROOT / ".env.openrouter")
    parser.add_argument("--out-dir", type=Path, default=PROJECT_DIR / "outputs" / "qwen_validator_loop")
    parser.add_argument("--run-name", default="")
    args = parser.parse_args()

    load_env_file(args.env_file)
    markdown_text = args.markdown_path.read_text(encoding="utf-8")
    run_dir = args.out_dir / (args.run_name or args.markdown_path.stem)
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "input.md").write_text(markdown_text, encoding="utf-8")

    current_ir = None
    current_prompt = build_initial_prompt(markdown_text, args.diagram_type)
    final_report = {}
    for round_index in range(1, args.max_rounds + 1):
        round_dir = run_dir / f"round_{round_index}"
        round_dir.mkdir(parents=True, exist_ok=True)
        (round_dir / "prompt.txt").write_text(current_prompt, encoding="utf-8")
        response = chat_completion(
            model=args.model,
            messages=[{"role": "user", "content": current_prompt}],
            temperature=0.0,
            max_tokens=12000,
            response_format={"type": "json_object"},
        )
        response_text = extract_text_content(response)
        current_ir = parse_json(response_text)
        checks = validate_without_ground_truth(current_ir, markdown_text)
        report = summarize_checks(checks)
        report["round"] = round_index
        (round_dir / "qwen_response_raw.json").write_text(json.dumps(response, ensure_ascii=False, indent=2), encoding="utf-8")
        (round_dir / "qwen_response_text.txt").write_text(response_text, encoding="utf-8")
        (round_dir / "typed_graph_ir.json").write_text(json.dumps(current_ir, ensure_ascii=False, indent=2), encoding="utf-8")
        (round_dir / "validation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        final_report = report
        if report["passed"] and report["warning_count"] == 0:
            break
        if round_index == args.max_rounds:
            break
        current_prompt = build_repair_prompt(markdown_text, args.diagram_type, current_ir, report)

    assert current_ir is not None
    current_ir = normalize_typed_graph_ir(current_ir)
    final_checks = validate_without_ground_truth(current_ir, markdown_text)
    final_report = summarize_checks(final_checks)
    final_report["round"] = final_report.get("round") or args.max_rounds
    final_report["checks"] = final_checks
    final_dir = run_dir / "final"
    final_dir.mkdir(parents=True, exist_ok=True)
    output_base = safe_filename(args.run_name or current_ir.get("title") or args.markdown_path.stem)
    (final_dir / "typed_graph_ir.json").write_text(json.dumps(current_ir, ensure_ascii=False, indent=2), encoding="utf-8")
    (final_dir / "validation.json").write_text(json.dumps(final_report, ensure_ascii=False, indent=2), encoding="utf-8")
    dot_text = typed_ir_to_dot(current_ir)
    dot_path = final_dir / f"{output_base}.dot"
    svg_path = final_dir / f"{output_base}.svg"
    png_path = final_dir / f"{output_base}.png"
    dot_path.write_text(dot_text, encoding="utf-8")
    render_graphviz(dot_path, svg_path, png_path)
    summary = {
        "run_dir": str(run_dir),
        "final_ir": str(final_dir / "typed_graph_ir.json"),
        "final_validation": str(final_dir / "validation.json"),
        "png": str(png_path),
        "rounds": final_report.get("round"),
        "passed": final_report.get("passed"),
        "error_count": final_report.get("error_count"),
        "warning_count": final_report.get("warning_count"),
    }
    (run_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def build_initial_prompt(markdown_text: str, diagram_type: str) -> str:
    return f"""你是技术文档到流程图 graph IR 的抽取器。请只根据输入 MD 文档抽取 typed_graph_ir/v1 JSON。

严禁使用图片、ground truth、外部模板里的语义字段。不要输出 XML/DOT/Markdown，只输出 JSON object。
不要把 prompt 中没有、MD 中也没有的业务节点补进 JSON。

目标图类型：{diagram_type}

schema:
{{
  "schema_version": "typed_graph_ir/v1",
  "diagram_type": "{diagram_type}",
  "visual_profile": "flowchart",
  "title": "...",
  "containers": [],
  "nodes": [
    {{
      "id": "stable_snake_id",
      "kind": "start|end|process|decision|output|module|data|external",
      "label": "中文标签",
      "evidence": "MD 原文证据句",
      "data_objects": [],
      "visual_hint": ""
    }}
  ],
  "edges": [
    {{
      "id": "e1",
      "source": "node_id",
      "target": "node_id",
      "kind": "control_flow|branch|merge|data_flow|feedback",
      "label": "边标签/条件，可为空；最多4个中文字符",
      "evidence": "MD 原文证据句"
    }}
  ],
  "layout_constraints": {{}}
}}

通用抽取规则:
- 从 MD 中识别入口、结束、处理步骤、判断/汇聚节点、数据对象、输出结果。
- 如果 MD 描述“开始、启动、接收、导入、上传”等入口行为，可抽取 start 或入口 process；如果没有明确开始，不要凭空补具体业务开始节点。
- 如果 MD 描述“结束、返回、输出、完成、退出”等终止行为，可抽取 end 或 output；如果没有明确结束，不要凭空补具体业务结束节点。
- 如果 MD 描述“分别、并行、多路、分发、不同渠道、A/B/C流、多个队列”等结构，抽取 branch edges。
- 如果 MD 描述“融合、汇总、合并、统一、归一化、标准化、最终进入同一步骤”等结构，抽取 merge edges。
- 如果 MD 描述“判断、检测、校验、冲突、条件、是否、若/如果/当”等结构，可抽取 decision 节点。
- 如果 MD 描述“数据库、入库、存储、缓存、文件、表、索引”等对象，不要强行把动作节点变成 data_store；优先抽 process，并增加 data_objects 和 visual_hint。
- edge.label 只允许短关系词或条件词，最多4个中文字符，例如“通过”“不通过”“合格”“不合格”“复测”“补充”。不要把完整句子或长短语放进边标签，避免渲染时压线。
- 每个 node/edge 必须有 evidence，且 evidence 必须是 MD 原文里的句子。

输入 MD:
```md
{markdown_text}
```
"""


def build_repair_prompt(markdown_text: str, diagram_type: str, current_ir: dict, validation_report: dict) -> str:
    return f"""你是流程图 graph IR 修复器。请只根据 MD 原文、当前 JSON 和 validator checklist 修复 JSON。

严禁使用 ground truth 或图片。不要新增 MD 没有证据的业务节点。
如果 validator warning 合理但不应修复，请在 JSON 顶层增加 "validation_notes"，说明原因；否则修复结构。
只输出修复后的 JSON object。

图类型：{diagram_type}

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
{json.dumps(validation_report, ensure_ascii=False, indent=2)}
```

修复建议:
- dead_end: 判断该节点是终止分支、异常终止、人工处理终止，还是应该连回主流程/end。
- merge_in_degree: 如果 MD 明确有多路/多个流，请展开多个分支节点；如果 MD 只是概括三路结果且没有具体处理差异，可以保留并在 validation_notes 解释。
- node_cannot_reach_end: 如果该分支在业务上结束，也请连接到 end 或增加明确的终止节点。
- branch_label: 给条件分支补充 MD 中出现的条件标签。
"""


def parse_json(text: str) -> dict:
    import re

    stripped = text.strip()
    if stripped.startswith("{"):
        return json.loads(stripped)
    match = re.search(r"\{.*\}", stripped, flags=re.S)
    if not match:
        raise ValueError("No JSON object found in model response")
    return json.loads(match.group(0))


def render_graphviz(dot_path: Path, svg_path: Path, png_path: Path) -> None:
    dot_bin = shutil.which("dot")
    if not dot_bin:
        raise RuntimeError("Graphviz dot is not installed")
    subprocess.run([dot_bin, "-Tsvg", str(dot_path), "-o", str(svg_path)], check=True)
    postprocess_flowchart_svg_file(svg_path)
    geometry_errors = validate_flowchart_svg_geometry(svg_path.read_text(encoding="utf-8", errors="ignore"))
    if geometry_errors:
        (svg_path.parent / "geometry_validation.json").write_text(
            json.dumps({"passed": False, "errors": geometry_errors}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        raise RuntimeError(f"flowchart geometry validation failed: {len(geometry_errors)} edge/node intersections")
    (svg_path.parent / "geometry_validation.json").write_text(
        json.dumps({"passed": True, "errors": []}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    rsvg = shutil.which("rsvg-convert") or ("/opt/homebrew/bin/rsvg-convert" if Path("/opt/homebrew/bin/rsvg-convert").exists() else "")
    if rsvg:
        subprocess.run([rsvg, str(svg_path), "-o", str(png_path)], check=True)
    else:
        raise RuntimeError("rsvg-convert is required to render PNG from postprocessed SVG")


def load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def safe_filename(value: str) -> str:
    safe = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in str(value or "diagram")).strip("_")
    return safe or "diagram"


if __name__ == "__main__":
    main()
