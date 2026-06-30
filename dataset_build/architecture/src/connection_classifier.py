"""连接分类器：把 connections 分为 4 桶（adjacent / same_layer / cross_layer / unknown）。

按 spec §4.4：cross_layer 端点 normalize 发生在 aggregator 之前，
故同时暴露 normalize_cross_layer_endpoints 入口供 orchestrator 提前调用。

classifier 输出的每条 connection 都会带 _src_idx / _dst_idx，供 Phase 5 lane 分配使用。
"""
from __future__ import annotations

import copy
import logging
from typing import Any

logger = logging.getLogger(__name__)

ConnectionBucket = dict[str, list[dict[str, Any]]]


def classify_connections(
    connections: list[dict[str, Any]],
    architecture: dict[str, Any],
) -> ConnectionBucket:
    """按 layer_index 差距把 connections 分到 4 个桶。

    返回 {"adjacent": [...], "same_layer": [...], "cross_layer": [...], "unknown": [...]}。
    所有桶内 connection 都附加 _src_idx / _dst_idx 字段。
    """
    layer_index = _build_layer_index(architecture)
    buckets: ConnectionBucket = {
        "adjacent": [],
        "same_layer": [],
        "cross_layer": [],
        "unknown": [],
    }
    for conn in connections:
        if not isinstance(conn, dict):
            buckets["unknown"].append(conn if isinstance(conn, dict) else {})
            continue
        src = conn.get("source") or {}
        dst = conn.get("target") or {}
        src_layer = str(src.get("layer", "")).strip()
        dst_layer = str(dst.get("layer", "")).strip()
        if src_layer not in layer_index or dst_layer not in layer_index:
            logger.warning("classify_unknown_layer src=%r dst=%r", src_layer, dst_layer)
            buckets["unknown"].append(conn)
            continue
        src_idx = layer_index[src_layer]
        dst_idx = layer_index[dst_layer]
        diff = abs(src_idx - dst_idx)
        # 重要：每条 connection 都附 _src_idx / _dst_idx，供 lane 分配等下游使用
        decorated = copy.deepcopy(conn)
        decorated["_src_idx"] = src_idx
        decorated["_dst_idx"] = dst_idx
        if diff == 0:
            buckets["same_layer"].append(decorated)
        elif diff == 1:
            buckets["adjacent"].append(decorated)
        else:
            buckets["cross_layer"].append(_downgrade_to_layer(decorated))
    return buckets


def normalize_endpoint_field_names(connections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """容错 LLM 输出：把 endpoint 中误用的 "name" 字段 fallback 到 "section"/"item"。

    spec §4.1 endpoint 字段命名：
      - level=section：{level, layer, section}
      - level=item：{level, layer, section, item}
    若 LLM 输出 "name"，按 level 推断该字段应是 section 还是 item，并删除 "name"。
    """
    out: list[dict[str, Any]] = []
    for conn in connections:
        if not isinstance(conn, dict):
            out.append(conn)
            continue
        fixed = copy.deepcopy(conn)
        for endpoint_name in ("source", "target"):
            endpoint = fixed.get(endpoint_name)
            if not isinstance(endpoint, dict):
                continue
            if "name" not in endpoint:
                continue
            level = str(endpoint.get("level", "")).strip()
            name_value = endpoint.pop("name")
            target_field = "section" if level == "section" else ("item" if level == "item" else None)
            if target_field is None:
                continue
            if target_field not in endpoint or not endpoint.get(target_field):
                endpoint[target_field] = name_value
        out.append(fixed)
    return out


def normalize_cross_layer_endpoints(
    connections: list[dict[str, Any]],
    architecture: dict[str, Any],
) -> list[dict[str, Any]]:
    """orchestrator 提前调用：把 layer_idx 差 >=2 的 connection 端点 normalize 到 layer/layer。

    符合 spec §4.4 「在 aggregator 之前先 normalize」。返回新 list，不修改入参。
    """
    layer_index = _build_layer_index(architecture)
    out: list[dict[str, Any]] = []
    for conn in connections:
        if not isinstance(conn, dict):
            out.append(conn)
            continue
        src_layer = str((conn.get("source") or {}).get("layer", "")).strip()
        dst_layer = str((conn.get("target") or {}).get("layer", "")).strip()
        if src_layer not in layer_index or dst_layer not in layer_index:
            out.append(conn)
            continue
        diff = abs(layer_index[src_layer] - layer_index[dst_layer])
        if diff >= 2:
            out.append(_downgrade_to_layer(conn))
        else:
            out.append(conn)
    return out


def _build_layer_index(architecture: dict[str, Any]) -> dict[str, int]:
    out: dict[str, int] = {}
    layers = architecture.get("layers") or []
    if not isinstance(layers, list):
        return out
    for idx, layer in enumerate(layers):
        if not isinstance(layer, dict):
            continue
        name = str(layer.get("name", "")).strip()
        if name:
            out[name] = idx
    return out


def _downgrade_to_layer(connection: dict[str, Any]) -> dict[str, Any]:
    """把 cross_layer connection 的 source/target normalize 到 level=layer。

    保留 connection 顶层 metadata（id / label / note / relation_type / _src_idx / _dst_idx），
    并保留原始 endpoint 供 XML renderer 做更具体的视觉锚点。
    """
    out = copy.deepcopy(connection)
    if "_raw_source" not in out and isinstance(out.get("source"), dict):
        out["_raw_source"] = copy.deepcopy(out["source"])
    if "_raw_target" not in out and isinstance(out.get("target"), dict):
        out["_raw_target"] = copy.deepcopy(out["target"])
    for endpoint_name in ("source", "target"):
        endpoint = out.get(endpoint_name)
        if not isinstance(endpoint, dict):
            continue
        new_endpoint = {
            "level": "layer",
            "layer": str(endpoint.get("layer", "")).strip(),
        }
        out[endpoint_name] = new_endpoint
    return out
