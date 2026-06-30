from __future__ import annotations

from collections import defaultdict, deque
from typing import Any


def validate_without_ground_truth(ir: dict[str, Any], markdown_text: str = "") -> list[dict[str, Any]]:
    """Generic checklist validation for typed graph IR when no GT exists."""
    checks: list[dict[str, Any]] = []
    checks.extend(_schema_checks(ir))
    checks.extend(_node_edge_checks(ir))
    checks.extend(_evidence_checks(ir, markdown_text))
    if "流程图" in str(ir.get("diagram_type", "")):
        checks.extend(_flow_graph_checks(ir))
    return checks


def summarize_checks(checks: list[dict[str, Any]]) -> dict[str, Any]:
    errors = [check for check in checks if check["severity"] == "error"]
    warnings = [check for check in checks if check["severity"] == "warning"]
    return {
        "passed": not errors,
        "errors": errors,
        "warnings": warnings,
        "error_count": len(errors),
        "warning_count": len(warnings),
    }


def _schema_checks(ir: dict[str, Any]) -> list[dict[str, Any]]:
    checks = []
    if ir.get("schema_version") != "typed_graph_ir/v1":
        checks.append(error("schema_version", "schema_version must be typed_graph_ir/v1"))
    if not ir.get("diagram_type"):
        checks.append(error("diagram_type", "diagram_type is required"))
    if not isinstance(ir.get("nodes"), list) or not ir.get("nodes"):
        checks.append(error("nodes", "nodes must be a non-empty list"))
    if not isinstance(ir.get("edges"), list):
        checks.append(error("edges", "edges must be a list"))
    return checks


def _node_edge_checks(ir: dict[str, Any]) -> list[dict[str, Any]]:
    checks = []
    nodes = ir.get("nodes", [])
    edges = ir.get("edges", [])
    node_ids = [node.get("id", "") for node in nodes]
    node_set = set(node_ids)
    duplicates = sorted({node_id for node_id in node_ids if node_id and node_ids.count(node_id) > 1})
    if duplicates:
        checks.append(error("duplicate_node_ids", f"duplicate node ids: {duplicates}"))
    for node in nodes:
        if not node.get("id"):
            checks.append(error("node_id", "node missing id"))
        if not node.get("label"):
            checks.append(error("node_label", f"node {node.get('id')} missing label"))
        if not (node.get("semantic_type") or node.get("kind")):
            checks.append(warning("node_type", f"node {node.get('id')} missing semantic_type/kind"))
    for edge in edges:
        source = edge.get("source")
        target = edge.get("target")
        if source not in node_set:
            checks.append(error("edge_source", f"edge {edge.get('id')} source not found: {source}"))
        if target not in node_set:
            checks.append(error("edge_target", f"edge {edge.get('id')} target not found: {target}"))
        if source == target:
            checks.append(warning("self_loop", f"edge {edge.get('id')} is a self-loop"))
        if not (edge.get("relation_type") or edge.get("kind")):
            checks.append(warning("edge_type", f"edge {edge.get('id')} missing relation_type/kind"))
    return checks


def _evidence_checks(ir: dict[str, Any], markdown_text: str) -> list[dict[str, Any]]:
    checks = []
    if not markdown_text:
        return checks
    for node in ir.get("nodes", []):
        evidence = str(node.get("evidence", "")).strip()
        if not evidence:
            checks.append(warning("node_evidence", f"node {node.get('id')} missing evidence"))
        elif evidence not in markdown_text:
            checks.append(warning("node_evidence_not_in_md", f"node {node.get('id')} evidence not found verbatim in MD"))
    for edge in ir.get("edges", []):
        evidence = str(edge.get("evidence", "")).strip()
        if not evidence:
            checks.append(warning("edge_evidence", f"edge {edge.get('id')} missing evidence"))
        elif evidence not in markdown_text:
            checks.append(warning("edge_evidence_not_in_md", f"edge {edge.get('id')} evidence not found verbatim in MD"))
    return checks


def _flow_graph_checks(ir: dict[str, Any]) -> list[dict[str, Any]]:
    checks = []
    nodes = ir.get("nodes", [])
    edges = ir.get("edges", [])
    node_ids = {node.get("id") for node in nodes}
    node_by_id = {node.get("id"): node for node in nodes}
    outgoing: dict[str, list[dict[str, Any]]] = defaultdict(list)
    incoming: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for edge in edges:
        outgoing[edge.get("source")].append(edge)
        incoming[edge.get("target")].append(edge)

    start_nodes = [node for node in nodes if _node_kind(node) == "start"]
    end_nodes = [node for node in nodes if _node_kind(node) == "end"]
    if not start_nodes:
        checks.append(warning("flow_start", "flow has no explicit start node"))
    if not end_nodes:
        checks.append(warning("flow_end", "flow has no explicit end node"))

    connected = {edge.get("source") for edge in edges} | {edge.get("target") for edge in edges}
    for node_id in sorted(node_ids - connected):
        checks.append(error("isolated_node", f"node {node_id} has no incident edges"))

    for node in nodes:
        node_id = node.get("id")
        kind = _node_kind(node)
        if kind == "decision" and len(outgoing[node_id]) < 2:
            checks.append(warning("decision_out_degree", f"decision node {node_id} should have at least two outgoing branches"))
        if kind not in {"end", "output", "data_store"} and not outgoing[node_id]:
            checks.append(warning("dead_end", f"node {node_id} has no outgoing edge"))
        if kind not in {"start"} and not incoming[node_id]:
            checks.append(warning("unreachable_entry", f"node {node_id} has no incoming edge"))

    if start_nodes and end_nodes:
        reachable = _reachable_from([node["id"] for node in start_nodes], outgoing)
        for end in end_nodes:
            if end["id"] not in reachable:
                checks.append(error("end_unreachable", f"end node {end['id']} is not reachable from start"))
        for node_id in node_ids:
            if node_id not in reachable:
                checks.append(warning("node_unreachable_from_start", f"node {node_id} is not reachable from start"))
        reverse = _reverse_graph_reachable([node["id"] for node in end_nodes], incoming)
        for node_id in node_ids:
            if _node_kind(node_by_id.get(node_id, {})) in {"data_store", "output"}:
                continue
            if node_id not in reverse:
                checks.append(warning("node_cannot_reach_end", f"node {node_id} cannot reach an end node"))

    for edge in edges:
        edge_kind = edge.get("kind") or edge.get("relation_type")
        if edge_kind == "branch" and not edge.get("label"):
            checks.append(warning("branch_label", f"branch edge {edge.get('id')} should have condition label"))
        if edge_kind == "merge":
            target = edge.get("target")
            if len(incoming[target]) < 2:
                checks.append(warning("merge_in_degree", f"merge target {target} has fewer than two incoming edges"))
    return checks


def _reachable_from(starts: list[str], outgoing: dict[str, list[dict[str, Any]]]) -> set[str]:
    seen = set(starts)
    queue = deque(starts)
    while queue:
        current = queue.popleft()
        for edge in outgoing.get(current, []):
            target = edge.get("target")
            if target and target not in seen:
                seen.add(target)
                queue.append(target)
    return seen


def _reverse_graph_reachable(ends: list[str], incoming: dict[str, list[dict[str, Any]]]) -> set[str]:
    seen = set(ends)
    queue = deque(ends)
    while queue:
        current = queue.popleft()
        for edge in incoming.get(current, []):
            source = edge.get("source")
            if source and source not in seen:
                seen.add(source)
                queue.append(source)
    return seen


def _node_kind(node: dict[str, Any]) -> str:
    return str(node.get("semantic_type") or node.get("kind") or "")


def error(check: str, message: str) -> dict[str, str]:
    return {"severity": "error", "check": check, "message": message}


def warning(check: str, message: str) -> dict[str, str]:
    return {"severity": "warning", "check": check, "message": message}
