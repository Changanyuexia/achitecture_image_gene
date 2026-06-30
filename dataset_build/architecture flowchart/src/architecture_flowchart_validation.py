from __future__ import annotations

from collections import defaultdict, deque
from typing import Any


def validate_architecture_flowchart(ir: dict[str, Any], markdown_text: str = "") -> list[dict[str, str]]:
    checks: list[dict[str, str]] = []
    checks.extend(_schema_checks(ir))
    checks.extend(_container_node_edge_checks(ir))
    checks.extend(_grounding_checks(ir, markdown_text))
    checks.extend(_flow_checks(ir))
    return checks


def summarize_checks(checks: list[dict[str, str]]) -> dict[str, Any]:
    errors = [check for check in checks if check["severity"] == "error"]
    warnings = [check for check in checks if check["severity"] == "warning"]
    return {
        "passed": not errors,
        "errors": errors,
        "warnings": warnings,
        "error_count": len(errors),
        "warning_count": len(warnings),
    }


def _schema_checks(ir: dict[str, Any]) -> list[dict[str, str]]:
    checks: list[dict[str, str]] = []
    if ir.get("schema_version") != "architecture_flowchart_ir/v1":
        checks.append(error("schema_version", "schema_version must be architecture_flowchart_ir/v1"))
    if not ir.get("diagram_type"):
        checks.append(error("diagram_type", "diagram_type is required"))
    if not isinstance(ir.get("containers"), list) or not ir.get("containers"):
        checks.append(error("containers", "containers must be a non-empty list"))
    if not isinstance(ir.get("nodes"), list) or not ir.get("nodes"):
        checks.append(error("nodes", "nodes must be a non-empty list"))
    if not isinstance(ir.get("edges"), list):
        checks.append(error("edges", "edges must be a list"))
    return checks


def _container_node_edge_checks(ir: dict[str, Any]) -> list[dict[str, str]]:
    checks: list[dict[str, str]] = []
    containers = ir.get("containers", [])
    nodes = ir.get("nodes", [])
    edges = ir.get("edges", [])
    container_ids = [container.get("id", "") for container in containers]
    container_set = set(container_ids)
    node_ids = [node.get("id", "") for node in nodes]
    node_set = set(node_ids)

    for duplicate in sorted({cid for cid in container_ids if cid and container_ids.count(cid) > 1}):
        checks.append(error("duplicate_container_id", f"duplicate container id: {duplicate}"))
    for duplicate in sorted({nid for nid in node_ids if nid and node_ids.count(nid) > 1}):
        checks.append(error("duplicate_node_id", f"duplicate node id: {duplicate}"))

    diagram_type = str(ir.get("diagram_type", ""))
    swimlane_count = sum(1 for container in containers if container.get("kind") == "swimlane")
    if ("泳道" in diagram_type or "跨职能" in diagram_type) and swimlane_count < 2:
        checks.append(error("swimlane_count", "swimlane diagram should contain at least two swimlane containers"))
    if "接口通信拓扑图" in diagram_type and len(containers) < 1:
        checks.append(error("interface_container_count", "interface topology should contain at least one system/external container"))

    for container in containers:
        if not container.get("id"):
            checks.append(error("container_id", "container missing id"))
        if not container.get("label"):
            checks.append(error("container_label", f"container {container.get('id')} missing label"))

    for node in nodes:
        if not node.get("id"):
            checks.append(error("node_id", "node missing id"))
        if not node.get("label"):
            checks.append(error("node_label", f"node {node.get('id')} missing label"))
        if node.get("container") not in container_set:
            checks.append(error("node_container", f"node {node.get('id')} container not found: {node.get('container')}"))

    cross_container_edges = 0
    container_by_node = {node.get("id"): node.get("container") for node in nodes}
    for index, edge in enumerate(edges):
        source = edge.get("source")
        target = edge.get("target")
        if source not in node_set:
            checks.append(error("edge_source", f"edge {index} source not found: {source}"))
        if target not in node_set:
            checks.append(error("edge_target", f"edge {index} target not found: {target}"))
        if source in container_by_node and target in container_by_node and container_by_node[source] != container_by_node[target]:
            cross_container_edges += 1
    if cross_container_edges == 0:
        checks.append(warning("cross_container_edges", "no cross-container edges detected"))
    return checks


def _grounding_checks(ir: dict[str, Any], markdown_text: str) -> list[dict[str, str]]:
    if not markdown_text:
        return []
    checks: list[dict[str, str]] = []
    total = 0
    grounded = 0
    normalized = _compact(markdown_text)

    for container in ir.get("containers", []):
        total += 1
        if _is_grounded(container.get("label", ""), normalized):
            grounded += 1
    for node in ir.get("nodes", []):
        total += 1
        label = node.get("label", "")
        evidence = node.get("evidence", "")
        if _is_grounded(label, normalized) or _is_grounded(evidence, normalized):
            grounded += 1
    if total:
        ratio = grounded / total
        if ratio < 0.6:
            checks.append(error("grounding_coverage", f"grounded_items_ratio_below_60_percent:{grounded}/{total}"))
        elif ratio < 0.8:
            checks.append(warning("grounding_coverage", f"grounded_items_ratio_below_80_percent:{grounded}/{total}"))
    return checks


def _flow_checks(ir: dict[str, Any]) -> list[dict[str, str]]:
    checks: list[dict[str, str]] = []
    node_ids = {node.get("id") for node in ir.get("nodes", [])}
    outgoing: dict[str, list[str]] = defaultdict(list)
    incoming: dict[str, list[str]] = defaultdict(list)
    for edge in ir.get("edges", []):
        source = edge.get("source")
        target = edge.get("target")
        if source in node_ids and target in node_ids:
            outgoing[source].append(target)
            incoming[target].append(source)
    connected = set(outgoing) | set(incoming)
    for node_id in sorted(node_ids - connected):
        checks.append(warning("isolated_node", f"node has no incident edge: {node_id}"))

    # Architecture flowcharts often contain several local flows, so reachability is a warning rather than an error.
    starts = [node.get("id") for node in ir.get("nodes", []) if node.get("kind") in {"start", "input"}]
    if starts:
        reachable = _reachable(starts, outgoing)
        for node_id in sorted(node_ids - reachable):
            checks.append(warning("node_unreachable_from_start", f"node not reachable from start: {node_id}"))
    return checks


def _reachable(starts: list[str], outgoing: dict[str, list[str]]) -> set[str]:
    seen = set(starts)
    queue = deque(starts)
    while queue:
        current = queue.popleft()
        for nxt in outgoing.get(current, []):
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return seen


def _is_grounded(value: str, compact_markdown: str) -> bool:
    key = _compact(value)
    if not key:
        return False
    if key in compact_markdown:
        return True
    parts = [part for part in key.replace("（", "(").replace("）", ")").replace("/", " ").replace("->", " ").split() if len(part) >= 2]
    return bool(parts and any(part in compact_markdown for part in parts))


def _compact(value: str) -> str:
    return "".join(str(value or "").split()).lower()


def error(code: str, message: str) -> dict[str, str]:
    return {"severity": "error", "code": code, "message": message}


def warning(code: str, message: str) -> dict[str, str]:
    return {"severity": "warning", "code": code, "message": message}
