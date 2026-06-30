from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

from flowchart_normalizer import normalize_typed_graph_ir
from openrouter_client import chat_completion, extract_text_content
from typed_graph_validation import summarize_checks, validate_without_ground_truth


logger = logging.getLogger(__name__)


def run_stage1(
    markdown_path: Path,
    out_dir: Path,
    *,
    diagram_type: str,
    model: str,
    run_name: str = "",
    max_rounds: int = 3,
    max_tokens: int = 4000,
) -> dict[str, Any]:
    """执行流程图阶段 I：MD -> typed graph IR。"""
    markdown_text = Path(markdown_path).read_text(encoding="utf-8")
    run_dir = Path(out_dir) / (run_name or Path(markdown_path).stem)
    stage1_dir = run_dir / "stage1"
    stage1_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "input.md").write_text(markdown_text, encoding="utf-8")

    current_ir: dict[str, Any] | None = None
    current_prompt = build_initial_prompt(markdown_text, diagram_type)
    final_report: dict[str, Any] = {}
    for round_index in range(1, max_rounds + 1):
        round_dir = stage1_dir / f"round_{round_index}"
        round_dir.mkdir(parents=True, exist_ok=True)
        (round_dir / "prompt.txt").write_text(current_prompt, encoding="utf-8")

        response: dict[str, Any] = {}
        response_text = ""
        try:
            response = chat_completion(
                model=model,
                messages=[{"role": "user", "content": current_prompt}],
                temperature=0.0,
                max_tokens=max_tokens,
                response_format={"type": "json_object"},
            )
            response_text = extract_text_content(response)
            current_ir = normalize_typed_graph_ir(parse_json(response_text))
        except Exception as exc:
            _write_json(round_dir / "qwen_response_raw.json", response)
            (round_dir / "qwen_response_text.txt").write_text(response_text, encoding="utf-8")
            if current_ir is not None:
                logger.warning(
                    "stage1 round %s failed to parse model response: %s; keeping last valid IR",
                    round_index,
                    exc,
                )
                final_report.setdefault("warnings", []).append(
                    {
                        "severity": "warning",
                        "check": "repair_round_parse_failed",
                        "message": f"repair round {round_index} was ignored because the model response was not valid JSON: {exc}",
                    }
                )
                final_report["warning_count"] = len(final_report.get("warnings", []))
                _write_json(round_dir / "validation.json", final_report)
                break
            final_report = {
                "passed": False,
                "round": round_index,
                "error_count": 1,
                "warning_count": 0,
                "errors": [{"code": "model_response_parse_failed", "message": str(exc)}],
                "checks": [],
            }
            _write_json(round_dir / "validation.json", final_report)
            if round_index < max_rounds:
                logger.warning("stage1 round %s failed to parse model response: %s; retrying", round_index, exc)
                continue
            raise
        checks = validate_without_ground_truth(current_ir, markdown_text)
        final_report = summarize_checks(checks)
        final_report["round"] = round_index
        final_report["checks"] = checks

        _write_json(round_dir / "qwen_response_raw.json", response)
        (round_dir / "qwen_response_text.txt").write_text(response_text, encoding="utf-8")
        _write_json(round_dir / "typed_graph_ir.json", current_ir)
        _write_json(round_dir / "validation.json", final_report)

        if final_report["passed"] and final_report["warning_count"] == 0:
            break
        if round_index < max_rounds:
            current_prompt = build_repair_prompt(markdown_text, diagram_type, current_ir, final_report)

    if current_ir is None:
        raise RuntimeError("stage1 did not produce typed graph IR")

    _write_json(stage1_dir / "typed_graph_ir.json", current_ir)
    _write_json(stage1_dir / "extraction_report.json", final_report)
    summary = {
        "passed": final_report.get("passed", False),
        "stage": "stage1",
        "stage1_dir": "stage1",
        "typed_graph_ir": "stage1/typed_graph_ir.json",
        "extraction_report": "stage1/extraction_report.json",
        "rounds": final_report.get("round"),
        "error_count": final_report.get("error_count"),
        "warning_count": final_report.get("warning_count"),
    }
    _write_json(run_dir / "summary.json", summary)
    return summary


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


def build_repair_prompt(
    markdown_text: str,
    diagram_type: str,
    current_ir: dict[str, Any],
    validation_report: dict[str, Any],
) -> str:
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


def parse_json(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("{"):
        return json.loads(stripped)
    match = re.search(r"\{.*\}", stripped, flags=re.S)
    if not match:
        raise ValueError("No JSON object found in model response")
    return json.loads(match.group(0))


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
