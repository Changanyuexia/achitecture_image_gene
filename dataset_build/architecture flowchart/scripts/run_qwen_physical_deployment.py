#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Any


PROJECT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
ARCH_SRC_DIR = REPO_ROOT / "dataset_build" / "architecture" / "src"
if str(ARCH_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(ARCH_SRC_DIR))
SCRIPTS_DIR = PROJECT_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from openrouter_client import chat_completion, extract_text_content  # noqa: E402
from render_physical_deployment import render as render_physical_svg  # noqa: E402


ZONE_COLORS = ["blue", "green", "orange", "purple", "gray"]
NODE_KINDS = {"client", "network", "server", "compute", "database", "storage", "bus", "ops"}
EDGE_KINDS = {"network", "service", "async", "data", "management"}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Qwen MD -> physical_deployment_ir -> validator -> SVG/PNG.")
    parser.add_argument("markdown_path", type=Path)
    parser.add_argument("--model", default="qwen/qwen3.6-27b")
    parser.add_argument("--env-file", type=Path, default=REPO_ROOT / ".env.openrouter")
    parser.add_argument("--out-dir", type=Path, default=PROJECT_DIR / "outputs" / "qwen_physical_deployment")
    parser.add_argument("--run-name", default="")
    parser.add_argument("--json-retry-rounds", type=int, default=2)
    parser.add_argument("--repair-rounds", type=int, default=1)
    parser.add_argument("--max-tokens", type=int, default=10000)
    args = parser.parse_args()

    load_env_file(args.env_file)
    markdown_text = args.markdown_path.read_text(encoding="utf-8")
    run_dir = args.out_dir / (args.run_name or args.markdown_path.stem)
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "input.md").write_text(markdown_text, encoding="utf-8")

    prompt = build_prompt(markdown_text)
    (run_dir / "prompt.txt").write_text(prompt, encoding="utf-8")
    response = chat_completion(
        model=args.model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.0,
        max_tokens=args.max_tokens,
        response_format={"type": "json_object"},
    )
    response_text = extract_text_content(response)
    (run_dir / "qwen_response_raw.json").write_text(json.dumps(response, ensure_ascii=False, indent=2), encoding="utf-8")
    (run_dir / "qwen_response_text.txt").write_text(response_text, encoding="utf-8")
    ir, parse_errors = parse_or_retry_json(response_text, prompt, args, run_dir)
    ir = normalize_ir(ir)
    validation = validate_ir(ir, markdown_text)

    for round_index in range(args.repair_rounds):
        if validation["passed"] and validation["warning_count"] == 0:
            break
        repair_prompt = build_repair_prompt(markdown_text, ir, validation)
        (run_dir / f"repair_{round_index + 1}_prompt.txt").write_text(repair_prompt, encoding="utf-8")
        repair_response = chat_completion(
            model=args.model,
            messages=[{"role": "user", "content": repair_prompt}],
            temperature=0.0,
            max_tokens=args.max_tokens,
            response_format={"type": "json_object"},
        )
        repair_text = extract_text_content(repair_response)
        (run_dir / f"repair_{round_index + 1}_response_raw.json").write_text(json.dumps(repair_response, ensure_ascii=False, indent=2), encoding="utf-8")
        (run_dir / f"repair_{round_index + 1}_response_text.txt").write_text(repair_text, encoding="utf-8")
        repaired, retry_errors = parse_or_retry_json(repair_text, repair_prompt, args, run_dir / f"repair_{round_index + 1}")
        parse_errors.extend(retry_errors)
        ir = normalize_ir(repaired)
        validation = validate_ir(ir, markdown_text)

    validation["parse_errors"] = parse_errors
    validation["model"] = args.model
    (run_dir / "hybrid_ir.json").write_text(json.dumps(ir, ensure_ascii=False, indent=2), encoding="utf-8")
    (run_dir / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2), encoding="utf-8")

    output_base = safe_filename(args.run_name or args.markdown_path.stem)
    svg_path = run_dir / f"{output_base}.svg"
    png_path = run_dir / f"{output_base}.png"
    if validation["passed"]:
        svg_path.write_text(render_physical_svg(ir), encoding="utf-8")
        render_png(svg_path, png_path)

    print(json.dumps({
        "run_dir": str(run_dir),
        "ir": str(run_dir / "hybrid_ir.json"),
        "validation": str(run_dir / "validation.json"),
        "svg": str(svg_path) if svg_path.exists() else "",
        "png": str(png_path) if png_path.exists() else "",
        "passed": validation["passed"],
        "error_count": validation["error_count"],
        "warning_count": validation["warning_count"],
    }, ensure_ascii=False, indent=2))


def build_prompt(markdown_text: str) -> str:
    return f"""你是技术文档到物理部署架构图 IR 的抽取器。只根据输入 MD 输出 physical_deployment_ir/v1 JSON。

不要输出 Markdown，不要解释，不要使用图片、参考答案或外部模板中的业务字段。

schema:
{{
  "schema_version": "physical_deployment_ir/v1",
  "diagram_type": "物理部署架构图",
  "title": "图标题",
  "zones": [
    {{"id": "stable_snake_id", "label": "部署区/逻辑层/资源区名称", "color": "blue|green|orange|purple|gray", "order": 1, "placement": "top|bottom", "evidence": "MD 原文证据"}}
  ],
  "nodes": [
    {{"id": "stable_snake_id", "label": "短标签", "kind": "client|network|server|compute|database|storage|bus|ops", "zone": "zone_id", "evidence": "MD 原文证据"}}
  ],
  "edges": [
    {{"source": "node_id", "target": "node_id", "kind": "network|service|async|data|management", "label": "短标签，可为空", "evidence": "MD 原文证据"}}
  ]
}}

抽取规则：
1. zones 抽部署分区、逻辑层、物理部署模式或外部/运维资源区；不要把具体服务器或数据库抽成 zone。
2. 文档明确“接入层、应用层、服务层、数据层”等层次时，优先抽为按顺序排列的 top zones。
3. 文档明确“单机部署、小规模集群、大规模集群、运维、安全、监控、外部资源”等支撑项时，可抽为 bottom zone 或 gray zone。
4. nodes 抽实际可部署或可运行的组件、服务器、网关、负载均衡、微服务、消息队列、缓存、数据库、文件存储、部署模式。
5. 数据产物、网络带宽、存储容量、计算资源等非模块对象，除非明确是组件，否则优先作为 edge.label 或 evidence，不要抽成 node。
6. edges 只抽有 MD 证据的依赖关系。层级顺序可抽为 network/service/data：接入 -> 应用 -> 服务 -> 数据。
7. “单机部署/小规模集群部署/大规模集群部署”等部署模式通常是底部说明节点；除非 MD 明确写出某组件部署到某模式，不要从业务组件连到部署模式节点。
8. 同一对节点同一语义只保留一条边；反向关系只有 MD 明确双向通信时才保留，且语义相同应合并为一条关系。
9. source/target 必须来自 nodes[].id，不能是 zone id。
10. evidence 必须是 MD 原文短句。
11. 如果 MD 只描述某层负责能力，没有列全具体节点，为该层抽 1-3 个最明确的代表组件，不要过度脑补。

输入 MD：
```md
{markdown_text}
```
"""


def build_repair_prompt(markdown_text: str, ir: dict[str, Any], validation: dict[str, Any]) -> str:
    return f"""你是 physical_deployment_ir/v1 修复器。根据 validation 和 MD 修复当前 IR。

只输出完整 JSON object。不要解释，不要 Markdown。
修复目标：schema 合法、端点存在、去重、去除无证据节点、补齐空 zone 的代表节点、修正 edge kind。

validation:
```json
{json.dumps(validation, ensure_ascii=False, indent=2)}
```

current_ir:
```json
{json.dumps(ir, ensure_ascii=False, indent=2)}
```

输入 MD：
```md
{markdown_text}
```
"""


def normalize_ir(ir: dict[str, Any]) -> dict[str, Any]:
    ir.setdefault("schema_version", "physical_deployment_ir/v1")
    ir.setdefault("diagram_type", "物理部署架构图")
    ir.setdefault("title", "物理部署架构示意图")
    zones = ir.setdefault("zones", [])
    for index, zone in enumerate(zones):
        zone.setdefault("id", f"zone_{index + 1}")
        zone.setdefault("label", zone["id"])
        zone.setdefault("color", ZONE_COLORS[index % len(ZONE_COLORS)])
        zone.setdefault("order", index + 1)
        zone.setdefault("placement", "top")
        if zone["placement"] not in {"top", "bottom"}:
            zone["placement"] = "top"
    zone_ids = {zone.get("id") for zone in zones}
    for node in ir.setdefault("nodes", []):
        node.setdefault("kind", "server")
        if node.get("kind") not in NODE_KINDS:
            node["kind"] = infer_node_kind(str(node.get("label", "")))
        if node.get("zone") not in zone_ids and zones:
            node["zone"] = zones[0]["id"]
    ir["edges"] = compact_edges(ir.setdefault("edges", []))
    return ir


def compact_edges(edges: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: dict[tuple[str, str, str], dict[str, Any]] = {}
    for edge in edges:
        source = str(edge.get("source") or "")
        target = str(edge.get("target") or "")
        if not source or not target or source == target:
            continue
        kind = str(edge.get("kind") or "service")
        if kind not in EDGE_KINDS:
            kind = "service"
        reverse_key = (target, source, kind)
        if reverse_key in merged and not edge.get("label"):
            merged[reverse_key]["bidirectional"] = True
            continue
        key = (source, target, kind)
        if key not in merged:
            item = dict(edge)
            item["kind"] = kind
            item.setdefault("label", "")
            merged[key] = item
    return list(merged.values())


def infer_node_kind(label: str) -> str:
    if any(token in label for token in ["数据库", "数据层", "库"]):
        return "database"
    if any(token in label for token in ["存储", "文件"]):
        return "storage"
    if any(token in label for token in ["队列", "总线", "Kafka"]):
        return "bus"
    if any(token in label for token in ["网关", "负载", "防火墙", "网络"]):
        return "network"
    if any(token in label for token in ["运维", "监控", "安全"]):
        return "ops"
    if any(token in label for token in ["模型", "计算", "训练"]):
        return "compute"
    return "server"


def validate_ir(ir: dict[str, Any], markdown_text: str) -> dict[str, Any]:
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    if ir.get("schema_version") != "physical_deployment_ir/v1":
        errors.append(check("schema_version", "schema_version must be physical_deployment_ir/v1"))
    zones = ir.get("zones", [])
    nodes = ir.get("nodes", [])
    edges = ir.get("edges", [])
    if not isinstance(zones, list) or not zones:
        errors.append(check("zones", "zones must be a non-empty list"))
    if not isinstance(nodes, list) or not nodes:
        errors.append(check("nodes", "nodes must be a non-empty list"))
    if not isinstance(edges, list):
        errors.append(check("edges", "edges must be a list"))
    zone_ids = [zone.get("id") for zone in zones if isinstance(zone, dict)]
    node_ids = [node.get("id") for node in nodes if isinstance(node, dict)]
    for duplicate in sorted({item for item in zone_ids if item and zone_ids.count(item) > 1}):
        errors.append(check("duplicate_zone_id", f"duplicate zone id: {duplicate}"))
    for duplicate in sorted({item for item in node_ids if item and node_ids.count(item) > 1}):
        errors.append(check("duplicate_node_id", f"duplicate node id: {duplicate}"))
    zone_set = set(zone_ids)
    node_set = set(node_ids)
    for node in nodes:
        if node.get("zone") not in zone_set:
            errors.append(check("node_zone", f"node {node.get('id')} zone not found: {node.get('zone')}"))
    for index, edge in enumerate(edges):
        if edge.get("source") not in node_set:
            errors.append(check("edge_source", f"edge {index} source not found: {edge.get('source')}"))
        if edge.get("target") not in node_set:
            errors.append(check("edge_target", f"edge {index} target not found: {edge.get('target')}"))
    used_nodes = {edge.get("source") for edge in edges} | {edge.get("target") for edge in edges}
    for node_id in sorted(node_set - used_nodes):
        warnings.append(check("isolated_node", f"node has no incident edge: {node_id}"))
    grounded_total = 0
    grounded_count = 0
    compact_md = compact(markdown_text)
    for item in list(zones) + list(nodes):
        grounded_total += 1
        if compact(str(item.get("label", ""))) in compact_md or compact(str(item.get("evidence", ""))) in compact_md:
            grounded_count += 1
    if grounded_total and grounded_count / grounded_total < 0.6:
        errors.append(check("grounding_coverage", f"grounded_items_ratio_below_60_percent:{grounded_count}/{grounded_total}"))
    return {
        "passed": not errors,
        "errors": errors,
        "warnings": warnings,
        "error_count": len(errors),
        "warning_count": len(warnings),
    }


def parse_or_retry_json(response_text: str, prompt: str, args: argparse.Namespace, run_dir: Path) -> tuple[dict[str, Any], list[str]]:
    run_dir.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    current_text = response_text
    for round_index in range(args.json_retry_rounds + 1):
        try:
            return parse_json(current_text), errors
        except Exception as exc:
            errors.append(f"json_parse_round_{round_index + 1}:{exc}")
            if round_index >= args.json_retry_rounds:
                raise
            retry_prompt = (
                "你上一次输出不是合法 JSON。请只重输一个合法 JSON object，不要解释，不要 Markdown。\n"
                f"解析错误：{exc}\n上一次输出：\n{current_text[:4000]}\n原任务：\n{prompt}"
            )
            retry_response = chat_completion(
                model=args.model,
                messages=[{"role": "user", "content": retry_prompt}],
                temperature=0.0,
                max_tokens=args.max_tokens,
                response_format={"type": "json_object"},
            )
            current_text = extract_text_content(retry_response)
            (run_dir / f"json_retry_{round_index + 1}.txt").write_text(current_text, encoding="utf-8")
    raise RuntimeError("unreachable_json_retry_state")


def parse_json(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("```"):
        import re
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped)
        stripped = re.sub(r"\s*```$", "", stripped).strip()
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start >= 0 and end > start:
        return json.loads(stripped[start:end + 1])
    raise ValueError("no_json_object_found")


def check(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": message}


def compact(value: str) -> str:
    return "".join(str(value or "").split()).lower()


def render_png(svg_path: Path, png_path: Path) -> None:
    import shutil
    import subprocess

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


def safe_filename(value: str) -> str:
    safe = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in str(value or "diagram")).strip("_")
    return safe or "diagram"


if __name__ == "__main__":
    main()
