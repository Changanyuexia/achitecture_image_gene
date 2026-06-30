#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys


PROJECT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = PROJECT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
ARCH_SRC_DIR = REPO_ROOT / "dataset_build" / "architecture" / "src"
if str(ARCH_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(ARCH_SRC_DIR))
SCRIPTS_DIR = PROJECT_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from architecture_flowchart_validation import summarize_checks, validate_architecture_flowchart  # noqa: E402
from openrouter_client import chat_completion, extract_text_content  # noqa: E402
from render_architecture_flowchart_template import render_svg  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Qwen MD -> architecture_flowchart_ir -> validator -> SVG/PNG.")
    parser.add_argument("markdown_path", type=Path)
    parser.add_argument("--diagram-type", default="架构流程图 / 跨职能泳道流程图")
    parser.add_argument("--model", default="qwen/qwen3.6-27b")
    parser.add_argument("--env-file", type=Path, default=REPO_ROOT / ".env.openrouter")
    parser.add_argument("--out-dir", type=Path, default=PROJECT_DIR / "outputs" / "qwen")
    parser.add_argument("--run-name", default="")
    parser.add_argument("--json-retry-rounds", type=int, default=2)
    parser.add_argument("--max-tokens", type=int, default=12000)
    parser.add_argument("--layout-engine", choices=["auto", "template", "elk"], default="auto")
    parser.add_argument("--extraction-mode", choices=["single", "staged"], default="staged")
    parser.add_argument("--repair-rounds", type=int, default=1)
    args = parser.parse_args()

    load_env_file(args.env_file)
    markdown_text = args.markdown_path.read_text(encoding="utf-8")
    run_dir = args.out_dir / (args.run_name or args.markdown_path.stem)
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "input.md").write_text(markdown_text, encoding="utf-8")

    try:
        if args.extraction_mode == "staged":
            ir, parse_errors, trace = run_staged_extraction(markdown_text, args, run_dir)
        else:
            ir, parse_errors, trace = run_single_extraction(markdown_text, args, run_dir)
    except JsonRetryFailure as exc:
        validation = {
            "passed": False,
            "parse_errors": exc.parse_errors,
            "errors": [{"severity": "error", "code": "json_parse_retry_failed", "message": "Qwen did not return valid JSON"}],
            "warnings": [],
            "trace": getattr(exc, "trace", []),
        }
        (run_dir / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"run_dir": str(run_dir), **validation}, ensure_ascii=False, indent=2))
        return

    ir = normalize_ir(ir, args.diagram_type)
    checks = validate_architecture_flowchart(ir, markdown_text)
    validation = summarize_checks(checks)
    if args.extraction_mode == "staged" and args.repair_rounds > 0 and (not validation["passed"] or validation["warning_count"] > 0):
        repaired = maybe_repair_ir(ir, markdown_text, validation, args, run_dir, trace)
        if repaired is not None:
            ir = normalize_ir(repaired, args.diagram_type)
            checks = validate_architecture_flowchart(ir, markdown_text)
            validation = summarize_checks(checks)
    validation["parse_errors"] = parse_errors
    validation["model"] = args.model
    validation["diagram_type"] = args.diagram_type
    validation["extraction_mode"] = args.extraction_mode
    validation["trace"] = trace
    (run_dir / "hybrid_ir.json").write_text(json.dumps(ir, ensure_ascii=False, indent=2), encoding="utf-8")
    (run_dir / "validation.json").write_text(json.dumps(validation, ensure_ascii=False, indent=2), encoding="utf-8")

    if validation["passed"]:
        svg = render_svg(ir, layout_engine=args.layout_engine)
        output_base = safe_filename(args.run_name or ir.get("title") or args.markdown_path.stem)
        svg_path = run_dir / f"{output_base}.svg"
        png_path = run_dir / f"{output_base}.png"
        svg_path.write_text(svg, encoding="utf-8")
        render_png(svg_path, png_path)
    else:
        output_base = safe_filename(args.run_name or args.markdown_path.stem)

    print(json.dumps({
        "run_dir": str(run_dir),
        "ir": str(run_dir / "hybrid_ir.json"),
        "validation": str(run_dir / "validation.json"),
        "png": str(run_dir / f"{output_base}.png") if (run_dir / f"{output_base}.png").exists() else "",
        "passed": validation["passed"],
        "error_count": validation["error_count"],
        "warning_count": validation["warning_count"],
    }, ensure_ascii=False, indent=2))


def build_prompt(markdown_text: str, diagram_type: str) -> str:
    return f"""你是技术文档到架构流程图 IR 的抽取器。请只根据输入 MD 抽取 architecture_flowchart_ir/v1 JSON。

严禁使用图片、ground truth、参考答案或外部模板中的业务字段。不要输出 Markdown，不要输出解释，只输出 JSON object。

目标图类型：{diagram_type}

schema:
{{
  "schema_version": "architecture_flowchart_ir/v1",
  "diagram_type": "{diagram_type}",
  "title": "图标题",
  "containers": [
    {{
      "id": "stable_snake_id",
      "label": "泳道/系统/部门/模块名称",
      "kind": "swimlane|bus|external_group",
      "color": "blue|green|orange|dark"
    }}
  ],
  "nodes": [
    {{
      "id": "stable_snake_id",
      "label": "节点短标签",
      "kind": "process|component|loop|control|data_store|output|external|bus",
      "container": "container_id",
      "evidence": "MD 原文证据"
    }}
  ],
  "edges": [
    {{
      "source": "node_id",
      "target": "node_id",
      "kind": "flow|loop|control|data|cross_container|feedback",
      "label": "边标签，可为空",
      "evidence": "MD 原文证据"
    }}
  ]
}}

通用抽取规则：
1. 先抽泳道/系统/部门/模块分区，作为 containers。跨职能泳道图至少应有 2 个 swimlane。
2. 每个系统段落中的流程步骤、组件、输出、数据对象抽为 nodes，并挂到对应 container。
3. 文档描述“从A开始，经过B，完成C，最终D”时，抽 A->B->C->D 的 flow edges。
4. 文档描述“循环、闭环、持续迭代、反馈”时，抽 loop 或 feedback edges。
5. 文档描述“连接、桥梁、进入、输出至、反馈至、跨系统交互”时，抽 cross_container 或 data edges。
6. 只抽 MD 中有证据的节点和边，不要照搬图像中的文字，不要补不存在的节点。
7. evidence 必须来自 MD 原文短句。
8. edges 的 source/target 必须是 nodes[].id，严禁把 container id 作为边端点；如果交互对象是整个系统，请抽一个系统入口/出口/总线/外部资源节点作为端点。
9. 共享总线、Kafka、消息总线、地理信息系统、外部数据资源这类跨多个系统复用对象，只抽一个 bus 或 external_group 容器/锚点，不要在多个泳道中重复抽同名节点。
10. 抽取粒度要服务流程图可读性：相邻短动作如果在 MD 中属于同一业务步骤，合并成一个短标签节点；不要把“读取并返回”“分析并判定”等原文短语拆成两个无必要节点。
11. 同一对节点之间语义相同的边只保留一条。除非 MD 明确描述请求和响应两步，否则不要同时抽 A->B 和 B->A；返回结果优先作为 edge.label 或一个 feedback 边。
12. 模块内部普通处理步骤使用 flow/control/loop；只有跨 container 的交互才使用 cross_container/data/feedback。

接口通信拓扑图补充规则：
1. 如果目标图类型包含“接口通信拓扑图”，containers 至少应包含外部环境和系统边界/目标系统；如果文档只描述一个系统，也要把外部实体单独放入外部环境 container。
2. 如果目标图类型包含“接口通信拓扑图”，nodes 只抽外部实体、系统、子系统、模块、接口、资源管理类组件。
3. 数据集、文件、数据库数据、评估指标体系、评估模型、评估方案、评估报告等“传输内容/数据产物”优先作为 edge.label，不要抽成独立 node。
4. 只有当 MD 明确描述为“模块、接口、系统、库、资源管理模块、数据存储组件”时，才可抽为 node。
5. 接口通信拓扑图的 edges 表达模块之间的通信方向；长说明放入 evidence，label 只保留短数据名或接口名。

输入 MD：
```md
{markdown_text}
```
"""


COMMON_EXTRACTION_RULES = """
通用规则：
0. 不要输出任何分析、推理、解释、Markdown 或代码块；直接输出最终 JSON object。
1. 只依据 MD 原文，不使用图片、参考答案或业务模板。
2. ID 使用稳定 snake_case，不能重复；节点 ID 不能和容器 ID 重复。
3. evidence 必须是 MD 原文短句。
4. 不要编造不存在的节点和关系。
5. 粒度服务可读流程图：同一业务步骤中的连续短动作合并成一个短标签。
6. 总线、消息队列、Kafka、外部系统、共享数据资源不要在多个泳道里重复抽。
7. edges 的 source/target 必须是 nodes[].id，绝不能是 container id。
"""


def build_containers_prompt(markdown_text: str, diagram_type: str) -> str:
    return f"""你是架构流程图 IR 的阶段化抽取器。当前只做阶段 1：抽 containers。

目标图类型：{diagram_type}

只输出 JSON object，格式：
{{
  "title": "图标题",
  "containers": [
    {{"id": "stable_snake_id", "label": "分区/泳道/系统/外部资源名", "kind": "swimlane|bus|external_group", "color": "blue|green|orange|dark"}}
  ]
}}

容器抽取规则：
1. 泳道/系统/部门/模块分区抽为 swimlane。
2. Kafka/消息总线等全局共享通道抽为一个 bus container。
3. 地理信息系统、外部数据资源、外部规划系统等不属于主流程泳道的共享资源抽为 external_group。
4. 不要把具体流程步骤、组件、数据库抽成 container。
5. 跨职能/泳道/时序图的主泳道按 MD 出现顺序排列。
6. DFD 图允许同时有 swimlane 和 external_group；MD 明确“左侧/右侧竖向系统”的外部系统按图面主分区抽为 swimlane，MD 明确“底部/顶部横向外部数据源/资源”的共享资源抽为 external_group。
7. container label 尽量使用图面短名：例如“合成旅（营）规划模型库系统”可规范为“规划模型库系统”，但 evidence/节点仍保留原文含义。
{COMMON_EXTRACTION_RULES}

输入 MD：
```md
{markdown_text}
```
"""


def build_nodes_prompt(markdown_text: str, diagram_type: str, title: str, containers: list[dict]) -> str:
    return f"""你是架构流程图 IR 的阶段化抽取器。当前只做阶段 2：基于已确认 containers 抽 nodes。

目标图类型：{diagram_type}
图标题：{title}

已确认 containers：
```json
{json.dumps(containers, ensure_ascii=False, indent=2)}
```

只输出 JSON object，格式：
{{
  "nodes": [
    {{"id": "stable_snake_id", "label": "节点短标签", "kind": "process|component|loop|control|data_store|output|external|bus", "container": "container_id", "evidence": "MD 原文证据"}}
  ]
}}

节点抽取规则：
1. 每个 node.container 必须来自已确认 containers[].id。
2. 流程步骤、控制动作、组件、输出、数据库/资源库抽为 nodes。
3. 数据库、资源库、模型库、指标体系库、模板库抽 kind=data_store。
4. 共享消息总线若需要连接，抽一个 kind=bus 节点并放到 bus container。
5. external_group 内只放必要锚点节点；不要把外部资源拆成一串流程。
6. swimlane 容器不能为空。若 MD 只描述了系统本身而没有内部步骤，为该 swimlane 创建一个与容器同名的锚点节点，kind=external 或 component。
7. 不要为了每个动词都新建节点；“读取并返回”“分析并判定”“生成并下发”可合并。
8. 如果某个 external_group 或 bus 没有可落地节点，允许不为它创建节点。
{COMMON_EXTRACTION_RULES}

输入 MD：
```md
{markdown_text}
```
"""


def build_edges_prompt(markdown_text: str, diagram_type: str, title: str, containers: list[dict], nodes: list[dict]) -> str:
    return f"""你是架构流程图 IR 的阶段化抽取器。当前只做阶段 3：基于已确认 containers/nodes 抽 edges。

目标图类型：{diagram_type}
图标题：{title}

已确认 containers：
```json
{json.dumps(containers, ensure_ascii=False, indent=2)}
```

已确认 nodes：
```json
{json.dumps(nodes, ensure_ascii=False, indent=2)}
```

只输出 JSON object，格式：
{{
  "edges": [
    {{"source": "node_id", "target": "node_id", "kind": "flow|loop|control|data|cross_container|feedback", "label": "短标签，可为空", "evidence": "MD 原文证据"}}
  ]
}}

边抽取规则：
1. source/target 必须来自已确认 nodes[].id，严禁使用 container id。
2. 同一 container 内普通顺序关系用 flow/control/loop，不用 cross_container/data/feedback。
3. 跨 container 的交互用 cross_container；跨系统数据传递可用 data；明确“反馈/返回/闭环”才用 feedback。
4. 如果目标图类型或标题包含“时序/交互”，跨泳道主调用、下发、执行仍优先用 flow/control/data；不要把主流程默认标成 cross_container。只有最终反馈、返回结果、闭环才用 feedback。
5. 同一对节点同一语义只保留一条边；请求和返回没有明确分步时，不要抽双向边。
6. 大量外部资源给多个模块供数时，优先抽到对应锚点/核心节点的少量关键 data 边，不要给每个中间节点都连一遍。
7. 关系证据不足时宁可少抽，不要猜。
8. 主流程链路不要跳过图面中间核心节点直连远端节点；例如“启动/自检 -> 推演核心 -> 数据采集”不要抽成“自检 -> 数据采集”。
{COMMON_EXTRACTION_RULES}

输入 MD：
```md
{markdown_text}
```
"""


def build_repair_prompt(markdown_text: str, ir: dict, validation: dict, diagram_type: str) -> str:
    return f"""你是 architecture_flowchart_ir/v1 修复器。请根据 validation 和 MD 修复当前 IR。

要求：
1. 只输出完整 JSON object，不要 Markdown。
2. 保持 schema_version=architecture_flowchart_ir/v1。
3. 不要新增 MD 中无证据的业务节点。
4. 修复 container endpoint、重复边、孤立节点、edge kind 错误、过度拆分、总线重复等问题。
5. edges source/target 必须是 nodes[].id。

目标图类型：{diagram_type}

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


class JsonRetryFailure(Exception):
    def __init__(self, parse_errors: list[str], trace: list[dict] | None = None):
        super().__init__("json_parse_retry_failed")
        self.parse_errors = parse_errors
        self.trace = trace or []


def run_single_extraction(markdown_text: str, args: argparse.Namespace, run_dir: Path) -> tuple[dict, list[str], list[dict]]:
    trace: list[dict] = []
    prompt = build_prompt(markdown_text, args.diagram_type)
    (run_dir / "prompt.txt").write_text(prompt, encoding="utf-8")
    try:
        response = chat_completion(
            model=args.model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            max_tokens=args.max_tokens,
            response_format={"type": "json_object"},
        )
    except Exception as exc:
        raise JsonRetryFailure([f"initial_api_error:{exc}"], trace) from exc
    response_text = extract_text_content(response)
    (run_dir / "qwen_response_raw.json").write_text(json.dumps(response, ensure_ascii=False, indent=2), encoding="utf-8")
    (run_dir / "qwen_response_text.txt").write_text(response_text, encoding="utf-8")
    ir, parse_errors = parse_or_retry_json(response_text, prompt, args, run_dir)
    trace.append({"stage": "single", "ok": True, "parse_errors": parse_errors})
    return ir, parse_errors, trace


def run_staged_extraction(markdown_text: str, args: argparse.Namespace, run_dir: Path) -> tuple[dict, list[str], list[dict]]:
    parse_errors: list[str] = []
    trace: list[dict] = []

    containers_obj, errors = request_stage_json(
        "01_containers",
        build_containers_prompt(markdown_text, args.diagram_type),
        args,
        run_dir,
        trace,
    )
    parse_errors.extend(errors)
    containers = containers_obj.get("containers", []) if isinstance(containers_obj.get("containers"), list) else []
    title = containers_obj.get("title") or "架构流程图"

    nodes_obj, errors = request_stage_json(
        "02_nodes",
        build_nodes_prompt(markdown_text, args.diagram_type, title, containers),
        args,
        run_dir,
        trace,
    )
    parse_errors.extend(errors)
    nodes = nodes_obj.get("nodes", []) if isinstance(nodes_obj.get("nodes"), list) else []

    edges_obj, errors = request_stage_json(
        "03_edges",
        build_edges_prompt(markdown_text, args.diagram_type, title, containers, nodes),
        args,
        run_dir,
        trace,
    )
    parse_errors.extend(errors)
    edges = edges_obj.get("edges", []) if isinstance(edges_obj.get("edges"), list) else []

    ir = {
        "schema_version": "architecture_flowchart_ir/v1",
        "diagram_type": args.diagram_type,
        "title": title,
        "containers": containers,
        "nodes": nodes,
        "edges": edges,
    }
    (run_dir / "staged_raw_ir.json").write_text(json.dumps(ir, ensure_ascii=False, indent=2), encoding="utf-8")
    return ir, parse_errors, trace


def request_stage_json(
    stage: str,
    prompt: str,
    args: argparse.Namespace,
    run_dir: Path,
    trace: list[dict],
) -> tuple[dict, list[str]]:
    stage_dir = run_dir / "stages"
    stage_dir.mkdir(parents=True, exist_ok=True)
    (stage_dir / f"{stage}_prompt.txt").write_text(prompt, encoding="utf-8")
    try:
        response = chat_completion(
            model=args.model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            max_tokens=args.max_tokens,
            response_format={"type": "json_object"},
        )
    except Exception as exc:
        trace.append({"stage": stage, "ok": False, "error": f"api_error:{exc}"})
        raise JsonRetryFailure([f"{stage}_api_error:{exc}"], trace) from exc
    response_text = extract_text_content(response)
    (stage_dir / f"{stage}_raw.json").write_text(json.dumps(response, ensure_ascii=False, indent=2), encoding="utf-8")
    (stage_dir / f"{stage}_text.txt").write_text(response_text, encoding="utf-8")
    try:
        obj, parse_errors = parse_or_retry_json(response_text, prompt, args, stage_dir / stage)
    except JsonRetryFailure as exc:
        trace.append({"stage": stage, "ok": False, "parse_errors": exc.parse_errors})
        exc.trace = trace
        raise
    trace.append({
        "stage": stage,
        "ok": True,
        "parse_errors": parse_errors,
        "containers": len(obj.get("containers", [])) if isinstance(obj.get("containers"), list) else None,
        "nodes": len(obj.get("nodes", [])) if isinstance(obj.get("nodes"), list) else None,
        "edges": len(obj.get("edges", [])) if isinstance(obj.get("edges"), list) else None,
    })
    return obj, parse_errors


def maybe_repair_ir(
    ir: dict,
    markdown_text: str,
    validation: dict,
    args: argparse.Namespace,
    run_dir: Path,
    trace: list[dict],
) -> dict | None:
    prompt = build_repair_prompt(markdown_text, ir, validation, args.diagram_type)
    repair_dir = run_dir / "stages"
    repair_dir.mkdir(parents=True, exist_ok=True)
    (repair_dir / "04_repair_prompt.txt").write_text(prompt, encoding="utf-8")
    try:
        response = chat_completion(
            model=args.model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            max_tokens=args.max_tokens,
            response_format={"type": "json_object"},
        )
        response_text = extract_text_content(response)
        (repair_dir / "04_repair_raw.json").write_text(json.dumps(response, ensure_ascii=False, indent=2), encoding="utf-8")
        (repair_dir / "04_repair_text.txt").write_text(response_text, encoding="utf-8")
        repaired, parse_errors = parse_or_retry_json(response_text, prompt, args, repair_dir / "04_repair")
    except Exception as exc:
        trace.append({"stage": "04_repair", "ok": False, "error": str(exc)})
        return None
    trace.append({"stage": "04_repair", "ok": True, "parse_errors": parse_errors})
    return repaired


def parse_or_retry_json(response_text: str, prompt: str, args: argparse.Namespace, run_dir: Path) -> tuple[dict, list[str]]:
    run_dir.mkdir(parents=True, exist_ok=True)
    parse_errors: list[str] = []
    current_text = response_text
    current_prompt = prompt
    for round_index in range(args.json_retry_rounds + 1):
        try:
            return parse_json(current_text), parse_errors
        except Exception as exc:
            parse_errors.append(f"json_parse_round_{round_index + 1}:{exc}")
            if round_index >= args.json_retry_rounds:
                raise JsonRetryFailure(parse_errors)
            retry_prompt = (
                "你上一次输出不是合法 JSON。请只重输一个合法 JSON object，不要解释，不要 Markdown。\n\n"
                f"解析错误：{exc}\n\n"
                f"上一次输出：\n{current_text[:4000]}\n\n"
                f"原任务：\n{current_prompt}"
            )
            try:
                retry_response = chat_completion(
                    model=args.model,
                    messages=[{"role": "user", "content": retry_prompt}],
                    temperature=0.0,
                    max_tokens=args.max_tokens,
                    response_format={"type": "json_object"},
                )
            except Exception as retry_exc:
                parse_errors.append(f"json_retry_api_error_round_{round_index + 1}:{retry_exc}")
                raise JsonRetryFailure(parse_errors) from retry_exc
            current_text = extract_text_content(retry_response)
            current_prompt = retry_prompt
            (run_dir / f"json_retry_round_{round_index + 1}_prompt.txt").write_text(retry_prompt, encoding="utf-8")
            (run_dir / f"json_retry_round_{round_index + 1}_response_text.txt").write_text(current_text, encoding="utf-8")
    raise RuntimeError("unreachable_json_retry_state")


def parse_json(text: str) -> dict:
    stripped = text.strip()
    if stripped.startswith("```"):
        import re
        stripped = re.sub(r"^```(?:json)?\\s*", "", stripped)
        stripped = re.sub(r"\\s*```$", "", stripped).strip()
    if stripped.startswith("{"):
        return json.loads(stripped)
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start >= 0 and end > start:
        return json.loads(stripped[start:end + 1])
    raise ValueError("no_json_object_found")


def normalize_ir(ir: dict, diagram_type: str) -> dict:
    ir.setdefault("schema_version", "architecture_flowchart_ir/v1")
    ir.setdefault("diagram_type", diagram_type)
    ir.setdefault("title", "架构流程图")
    colors = ["blue", "green", "orange", "dark"]
    for index, container in enumerate(ir.get("containers", [])):
        normalize_common_fields(container)
        container.setdefault("kind", "swimlane")
        container.setdefault("color", colors[index % len(colors)])
    container_ids = {container.get("id") for container in ir.get("containers", []) if container.get("id")}
    sole_container = next(iter(container_ids)) if len(container_ids) == 1 else ""
    for node in ir.get("nodes", []):
        normalize_common_fields(node)
        if not node.get("container") and node.get("container_id"):
            node["container"] = node.get("container_id")
        if sole_container and node.get("container") not in container_ids:
            node["container"] = sole_container
        node.setdefault("kind", "process")
        node.setdefault("evidence", node.get("description", ""))
    for edge in ir.get("edges", []):
        normalize_common_fields(edge)
        edge["kind"] = normalize_edge_kind(edge.get("kind"))
        edge.setdefault("kind", "flow")
        edge.setdefault("label", "")
        edge.setdefault("evidence", edge.get("description", ""))
    normalize_bus_nodes(ir)
    ensure_edge_endpoints_are_nodes(ir)
    normalize_edge_kinds_by_container(ir)
    dedupe_edges(ir)
    return ir


def normalize_common_fields(item: dict) -> None:
    if not item.get("label") and item.get("name"):
        item["label"] = item.get("name")
    if not item.get("evidence") and item.get("description"):
        item["evidence"] = item.get("description")


def normalize_edge_kind(kind: object) -> str:
    value = str(kind or "flow")
    aliases = {
        "data_flow": "data",
        "interface_call": "cross_container",
        "control_flow": "flow",
        "dependency": "cross_container",
        "message": "cross_container",
    }
    return aliases.get(value, value)


def normalize_bus_nodes(ir: dict) -> None:
    nodes = ir.setdefault("nodes", [])
    bus_nodes = [node for node in nodes if node.get("kind") == "bus"]
    if not bus_nodes:
        return
    primary = bus_nodes[0]
    primary.setdefault("id", "shared_bus")
    bus_containers = [container for container in ir.setdefault("containers", []) if container.get("kind") == "bus"]
    target_container_id = bus_containers[0].get("id") if bus_containers else "bus_kafka"
    primary["container"] = target_container_id
    primary["kind"] = "bus"
    for container in ir.setdefault("containers", []):
        if container.get("id") == target_container_id:
            container["kind"] = "bus"
            container.setdefault("label", primary.get("label", "消息总线"))
            break
    else:
        ir["containers"].append({
            "id": target_container_id,
            "label": primary.get("label", "消息总线"),
            "kind": "bus",
            "color": "dark",
        })
    duplicate_bus_ids = {container.get("id") for container in bus_containers[1:] if container.get("id")}
    if duplicate_bus_ids:
        ir["containers"] = [container for container in ir["containers"] if container.get("id") not in duplicate_bus_ids]
        for node in nodes:
            if node.get("container") in duplicate_bus_ids:
                node["container"] = target_container_id
    remap = {node.get("id"): primary.get("id") for node in bus_nodes[1:] if node.get("id")}
    if remap:
        ir["nodes"] = [node for node in nodes if node.get("id") not in remap]
        for edge in ir.get("edges", []):
            if edge.get("source") in remap:
                edge["source"] = remap[edge.get("source")]
            if edge.get("target") in remap:
                edge["target"] = remap[edge.get("target")]


def ensure_edge_endpoints_are_nodes(ir: dict) -> None:
    nodes = ir.setdefault("nodes", [])
    node_ids = {node.get("id") for node in nodes}
    containers = {container.get("id"): container for container in ir.get("containers", [])}
    for edge in ir.get("edges", []):
        for endpoint in ("source", "target"):
            value = edge.get(endpoint)
            if value in node_ids or value not in containers:
                continue
            existing_anchor = select_container_anchor(nodes, value)
            if existing_anchor:
                edge[endpoint] = existing_anchor
                continue
            anchor_id = f"{value}_anchor"
            if anchor_id not in node_ids:
                container = containers[value]
                kind = "external" if container.get("kind") == "external_group" else ("bus" if container.get("kind") == "bus" else "component")
                nodes.append({
                    "id": anchor_id,
                    "label": container.get("label", value),
                    "kind": kind,
                    "container": value,
                    "evidence": f"container endpoint normalized: {container.get('label', value)}",
                })
                node_ids.add(anchor_id)
            edge[endpoint] = anchor_id


def select_container_anchor(nodes: list[dict], container_id: str) -> str:
    candidates = [node for node in nodes if node.get("container") == container_id]
    if not candidates:
        return ""
    priority = {"data_store": 0, "component": 1, "process": 2, "control": 3, "output": 4, "external": 5, "bus": 6}
    candidates.sort(key=lambda node: (priority.get(node.get("kind"), 9), str(node.get("id", ""))))
    return str(candidates[0].get("id") or "")


def normalize_edge_kinds_by_container(ir: dict) -> None:
    container_by_node = {node.get("id"): node.get("container") for node in ir.get("nodes", [])}
    sequence_like = is_sequence_like_diagram(ir)
    for edge in ir.get("edges", []):
        source_container = container_by_node.get(edge.get("source"))
        target_container = container_by_node.get(edge.get("target"))
        if source_container and target_container and source_container == target_container and edge.get("kind") in {"cross_container", "data", "feedback"}:
            edge["kind"] = "loop" if edge.get("kind") == "feedback" else "flow"
        elif source_container and target_container and source_container != target_container and edge.get("kind") == "flow" and not sequence_like:
            edge["kind"] = "cross_container"


def is_sequence_like_diagram(ir: dict) -> bool:
    text = f"{ir.get('diagram_type', '')} {ir.get('title', '')}".lower()
    return any(keyword in text for keyword in ["时序", "交互", "sequence"])


def dedupe_edges(ir: dict) -> None:
    seen = set()
    deduped = []
    for edge in ir.get("edges", []):
        key = (
            edge.get("source"),
            edge.get("target"),
            edge.get("kind"),
            str(edge.get("label", "")).strip(),
        )
        if key in seen:
            continue
        seen.add(key)
        deduped.append(edge)
    ir["edges"] = deduped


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
