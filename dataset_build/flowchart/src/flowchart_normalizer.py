from __future__ import annotations

import copy
from typing import Any


def normalize_typed_graph_ir(ir: dict[str, Any]) -> dict[str, Any]:
    """确定性规整 typed graph IR。

    流程图需要稳定的开始/结束哨兵节点。若模型漏抽 start/end，这里只补
    “开始/结束”结构节点，不新增具体业务步骤，避免渲染从任意业务框起笔。
    """
    normalized = copy.deepcopy(ir)
    normalized.setdefault("schema_version", "typed_graph_ir/v1")
    normalized.setdefault("visual_profile", "flowchart")
    normalized.setdefault("containers", [])
    normalized.setdefault("layout_constraints", {})
    normalized["nodes"] = [_normalize_node(node) for node in normalized.get("nodes", [])]
    normalized["edges"] = [_normalize_edge(edge) for edge in normalized.get("edges", [])]
    _merge_duplicate_end_nodes(normalized)
    _downgrade_single_branch_decisions(normalized)
    if "流程图" in str(normalized.get("diagram_type", "")):
        _ensure_flow_terminals(normalized)
    return normalized


def _normalize_node(node: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(node)
    if not normalized.get("kind") and normalized.get("semantic_type"):
        normalized["kind"] = str(normalized["semantic_type"])
    if not normalized.get("semantic_type") and normalized.get("kind"):
        normalized["semantic_type"] = str(normalized["kind"])
    normalized.setdefault("data_objects", [])
    normalized.setdefault("visual_hint", "")
    kind = normalized.get("kind")
    if not _is_data_store_like(normalized) and kind in {"start", "end"}:
        normalized["label"] = "开始" if kind == "start" else "结束"
    return normalized


def _normalize_edge(edge: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(edge)
    if not normalized.get("kind") and normalized.get("relation_type"):
        normalized["kind"] = str(normalized["relation_type"])
    if not normalized.get("relation_type") and normalized.get("kind"):
        normalized["relation_type"] = str(normalized["kind"])
    normalized["label"] = _compact_edge_label(str(normalized.get("label", "")))
    return normalized


def _compact_edge_label(label: str, max_chars: int = 4) -> str:
    clean = "".join(str(label).split())
    if len(clean) <= max_chars:
        return clean
    preferred = [
        "不符合",
        "不合格",
        "不通过",
        "未通过",
        "未达标",
        "复测确认",
        "回归验证",
        "补充审查",
        "通过",
        "合格",
        "达标",
        "异常",
        "失败",
        "成功",
        "输出",
        "输入",
        "返回",
        "复测",
        "回归",
        "补充",
    ]
    for phrase in preferred:
        if phrase in clean:
            return phrase[:max_chars]
    return clean[:max_chars]


def _is_data_store_like(node: dict[str, Any]) -> bool:
    visual_hint = node.get("visual_hint", "")
    kind = node.get("kind") or node.get("semantic_type") or ""
    return visual_hint in {"data_store", "database", "cylinder"} or kind == "data_store"


def _downgrade_single_branch_decisions(ir: dict[str, Any]) -> None:
    outgoing: dict[str, int] = {}
    for edge in ir.get("edges", []):
        source = str(edge.get("source", ""))
        if source:
            outgoing[source] = outgoing.get(source, 0) + 1
    for node in ir.get("nodes", []):
        node_id = str(node.get("id", ""))
        kind = str(node.get("kind") or node.get("semantic_type") or "")
        if kind == "decision" and outgoing.get(node_id, 0) < 2:
            node["kind"] = "process"
            node["semantic_type"] = "process"
            node["normalized_from_kind"] = "decision"


def _merge_duplicate_end_nodes(ir: dict[str, Any]) -> None:
    nodes = ir.get("nodes", [])
    edges = ir.get("edges", [])
    end_nodes = [
        node
        for node in nodes
        if not _is_data_store_like(node) and (node.get("kind") or node.get("semantic_type")) == "end"
    ]
    if len(end_nodes) <= 1:
        return

    canonical_id = _select_canonical_end_node(nodes, edges, end_nodes)
    duplicate_end_ids = {
        str(node.get("id", ""))
        for node in end_nodes
        if str(node.get("id", "")) and str(node.get("id", "")) != canonical_id
    }
    if not duplicate_end_ids:
        return

    ir["nodes"] = [
        node
        for node in nodes
        if str(node.get("id", "")) not in duplicate_end_ids
    ]
    redirected_edges: list[dict[str, Any]] = []
    seen_edges: set[tuple[str, str, str, str]] = set()
    for edge in edges:
        redirected = dict(edge)
        if str(redirected.get("source", "")) in duplicate_end_ids:
            redirected["source"] = canonical_id
        if str(redirected.get("target", "")) in duplicate_end_ids:
            redirected["target"] = canonical_id
        if redirected.get("source") == redirected.get("target"):
            continue
        edge_key = (
            str(redirected.get("source", "")),
            str(redirected.get("target", "")),
            str(redirected.get("kind") or redirected.get("relation_type") or "control_flow"),
            str(redirected.get("label", "")),
        )
        if edge_key in seen_edges:
            continue
        seen_edges.add(edge_key)
        redirected_edges.append(redirected)
    ir["edges"] = redirected_edges


def _select_canonical_end_node(
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    end_nodes: list[dict[str, Any]],
) -> str:
    node_order = {str(node.get("id", "")): index for index, node in enumerate(nodes)}
    depths = _node_depths(nodes, edges)
    return max(
        (str(node.get("id", "")) for node in end_nodes if str(node.get("id", ""))),
        key=lambda node_id: (depths.get(node_id, -1), node_order.get(node_id, -1)),
    )


def _node_depths(nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> dict[str, int]:
    node_ids = {str(node.get("id", "")) for node in nodes if str(node.get("id", ""))}
    start_ids = [
        str(node.get("id", ""))
        for node in nodes
        if str(node.get("id", "")) and (node.get("kind") or node.get("semantic_type")) == "start"
    ]
    if not start_ids:
        return {}
    depths = {node_id: 0 for node_id in start_ids}
    flow_edges = [
        (str(edge.get("source", "")), str(edge.get("target", "")))
        for edge in edges
        if str(edge.get("source", "")) in node_ids
        and str(edge.get("target", "")) in node_ids
        and (edge.get("kind") or edge.get("relation_type") or "control_flow") not in {"feedback", "data_flow"}
    ]
    for _ in range(max(len(node_ids), 1)):
        changed = False
        for source_id, target_id in flow_edges:
            if source_id not in depths:
                continue
            candidate_depth = depths[source_id] + 1
            if candidate_depth > depths.get(target_id, -1):
                depths[target_id] = candidate_depth
                changed = True
        if not changed:
            break
    return depths


def _ensure_flow_terminals(ir: dict[str, Any]) -> None:
    nodes = ir.get("nodes", [])
    edges = ir.get("edges", [])
    if not nodes:
        return
    node_ids = {str(node.get("id", "")) for node in nodes if str(node.get("id", ""))}
    start_ids = [
        str(node.get("id", ""))
        for node in nodes
        if str(node.get("id", "")) and not _is_data_store_like(node) and (node.get("kind") or node.get("semantic_type")) == "start"
    ]
    end_ids = [
        str(node.get("id", ""))
        for node in nodes
        if str(node.get("id", "")) and not _is_data_store_like(node) and (node.get("kind") or node.get("semantic_type")) == "end"
    ]
    if not start_ids:
        start_id = _unique_id(node_ids, "start")
        nodes.insert(0, {
            "id": start_id,
            "kind": "start",
            "semantic_type": "start",
            "label": "开始",
            "evidence": "normalized synthetic flow terminal",
            "data_objects": [],
            "visual_hint": "",
            "synthetic": True,
        })
        node_ids.add(start_id)
        for entry_id in _entry_node_ids(nodes, edges):
            edges.insert(0, {
                "id": _unique_edge_id(edges, f"e_{start_id}_{entry_id}"),
                "source": start_id,
                "target": entry_id,
                "kind": "control_flow",
                "relation_type": "control_flow",
                "label": "",
                "evidence": "normalized synthetic start edge",
                "synthetic": True,
            })
        start_ids = [start_id]
    if not end_ids:
        end_id = _unique_id(node_ids, "end")
        nodes.append({
            "id": end_id,
            "kind": "end",
            "semantic_type": "end",
            "label": "结束",
            "evidence": "normalized synthetic flow terminal",
            "data_objects": [],
            "visual_hint": "",
            "synthetic": True,
        })
        node_ids.add(end_id)
        for exit_id in _exit_node_ids(nodes, edges):
            if exit_id == end_id:
                continue
            edges.append({
                "id": _unique_edge_id(edges, f"e_{exit_id}_{end_id}"),
                "source": exit_id,
                "target": end_id,
                "kind": "control_flow",
                "relation_type": "control_flow",
                "label": "",
                "evidence": "normalized synthetic end edge",
                "synthetic": True,
            })


def _entry_node_ids(nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> list[str]:
    node_order = [str(node.get("id", "")) for node in nodes if str(node.get("id", ""))]
    incoming_control = {
        str(edge.get("target", ""))
        for edge in edges
        if _edge_kind(edge) not in {"data_flow", "feedback"}
    }
    entries = [
        node_id for node_id in node_order
        if node_id not in incoming_control
        and _node_kind_by_id(nodes, node_id) not in {"start", "end", "output", "data_store"}
    ]
    if entries:
        return [entries[0]]
    fallback = [
        node_id for node_id in node_order
        if _node_kind_by_id(nodes, node_id) not in {"start", "end", "output", "data_store"}
    ]
    return fallback[:1]


def _exit_node_ids(nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> list[str]:
    node_order = [str(node.get("id", "")) for node in nodes if str(node.get("id", ""))]
    outgoing_control = {
        str(edge.get("source", ""))
        for edge in edges
        if _edge_kind(edge) not in {"data_flow", "feedback"}
    }
    exits = [
        node_id for node_id in node_order
        if node_id not in outgoing_control
        and _node_kind_by_id(nodes, node_id) not in {"start", "end", "output", "data_store"}
    ]
    return exits


def _node_kind_by_id(nodes: list[dict[str, Any]], node_id: str) -> str:
    for node in nodes:
        if str(node.get("id", "")) == node_id:
            return str(node.get("kind") or node.get("semantic_type") or "")
    return ""


def _edge_kind(edge: dict[str, Any]) -> str:
    return str(edge.get("kind") or edge.get("relation_type") or "control_flow")


def _unique_id(existing: set[str], preferred: str) -> str:
    if preferred not in existing:
        return preferred
    index = 1
    while f"{preferred}_{index}" in existing:
        index += 1
    return f"{preferred}_{index}"


def _unique_edge_id(edges: list[dict[str, Any]], preferred: str) -> str:
    existing = {str(edge.get("id", "")) for edge in edges}
    if preferred not in existing:
        return preferred
    index = 1
    while f"{preferred}_{index}" in existing:
        index += 1
    return f"{preferred}_{index}"
