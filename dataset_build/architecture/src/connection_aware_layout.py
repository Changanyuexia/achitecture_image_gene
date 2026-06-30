"""连接感知布局预处理。

只做稳定的顺序调整：把参与 connections 的 section/item 向前移动，
让跨层或同层连接端点更容易落在相近列，减少长距离跨越。
"""
from __future__ import annotations

import copy
from typing import Any


def order_architecture_for_connections(architecture: dict[str, Any]) -> dict[str, Any]:
    connections = architecture.get("connections") or []
    if not isinstance(connections, list) or not connections:
        return architecture

    ordered = copy.deepcopy(architecture)
    # 关键：在 priority sort 之前先按 ORIGINAL 顺序快照 X 中心。
    # priority sort 会移动 sections，破坏 X 推断（按 layer 内等宽均分），
    # 但 _align_target_to_source_x 期望 source X 仍是原始位置。
    original_x_centers = _snapshot_section_x_centers(ordered)

    section_priority: dict[tuple[str, str], int] = {}
    item_priority: dict[tuple[str, str, str], int] = {}

    for index, connection in enumerate(connections):
        if not isinstance(connection, dict):
            continue
        for endpoint_name in ("source", "target"):
            endpoint = connection.get(endpoint_name)
            if not isinstance(endpoint, dict):
                continue
            layer = str(endpoint.get("layer", "")).strip()
            section = str(endpoint.get("section", "")).strip()
            item = str(endpoint.get("item", "")).strip()
            if layer and section:
                section_priority.setdefault((layer, section), index)
            if layer and section and item:
                item_priority.setdefault((layer, section, item), index)

    for layer in ordered.get("layers", []) or []:
        if not isinstance(layer, dict):
            continue
        layer_name = str(layer.get("name", "")).strip()
        sections = layer.get("sections")
        if isinstance(sections, list):
            layer["sections"] = sorted(
                sections,
                key=lambda section: (
                    section_priority.get((layer_name, str(section.get("title", "")).strip()), 10_000),
                    sections.index(section),
                ),
            )
            for section in layer["sections"]:
                if not isinstance(section, dict):
                    continue
                section_title = str(section.get("title", "")).strip()
                items = section.get("items")
                if isinstance(items, list):
                    section["items"] = sorted(
                        items,
                        key=lambda item: (
                            item_priority.get((layer_name, section_title, str(item).strip()), 10_000),
                            items.index(item),
                        ),
                    )

    ordered = _align_target_to_source_x(ordered, original_x_centers)
    return ordered


def _snapshot_section_x_centers(architecture: dict[str, Any]) -> dict[tuple[str, str], float]:
    """按 architecture 当前 sections 顺序快照每个 (layer, section) 的 X 中心。

    Layer 内 section 等宽均分 content_width。在 priority sort 之前调用，
    确保 _align_target_to_source_x 拿到的是原始位置。
    """
    content_width = float((architecture.get("layout") or {}).get("content_width", 1200))
    out: dict[tuple[str, str], float] = {}
    for layer in architecture.get("layers", []) or []:
        if not isinstance(layer, dict):
            continue
        layer_name = str(layer.get("name", "")).strip()
        sections = layer.get("sections") or []
        n = max(1, len(sections))
        slot_w = content_width / n
        for i, s in enumerate(sections):
            if not isinstance(s, dict):
                continue
            title = str(s.get("title", "")).strip()
            if title:
                out[(layer_name, title)] = slot_w * (i + 0.5)
    return out


def _align_target_to_source_x(
    architecture: dict[str, Any],
    original_x_centers: dict[tuple[str, str], float],
) -> dict[str, Any]:
    """相邻层 target section 按 |X_src - X_tgt| 就近重排（spec §4.2）。

    算法：
    1. source X 取自 original_x_centers（priority sort 前的快照）
    2. 按 connection 出现顺序对每条相邻层 connection：
       - target_section 已分配 → 跳过（first-write-wins）
       - 否则在 target_layer 找 |X_src - X_slot| 最小且未被占用的 slot
    3. 按分配结果对 target_layer.sections 重排
    """
    layers = architecture.get("layers") or []
    layer_index = {
        str(l.get("name", "")).strip(): idx
        for idx, l in enumerate(layers)
        if isinstance(l, dict)
    }
    content_width = float((architecture.get("layout") or {}).get("content_width", 1200))

    def _slot_centers_for(layer_obj: dict[str, Any]) -> list[float]:
        sections = layer_obj.get("sections") or []
        n = max(1, len(sections))
        slot_w = content_width / n
        return [slot_w * (i + 0.5) for i in range(n)]

    assigned: dict[str, dict[str, int]] = {}
    occupied: dict[str, set[int]] = {}
    connections = architecture.get("connections") or []
    for conn in connections:
        if not isinstance(conn, dict):
            continue
        src = conn.get("source") or {}
        dst = conn.get("target") or {}
        src_layer = str(src.get("layer", "")).strip()
        dst_layer = str(dst.get("layer", "")).strip()
        src_section = str(src.get("section", "")).strip()
        dst_section = str(dst.get("section", "")).strip()
        if not (src_layer and dst_layer and src_section and dst_section):
            continue
        if abs(layer_index.get(src_layer, -1) - layer_index.get(dst_layer, -2)) != 1:
            continue
        if dst_section in assigned.get(dst_layer, {}):
            continue
        src_x = original_x_centers.get((src_layer, src_section))
        if src_x is None:
            continue
        dst_layer_obj = next(
            (l for l in layers if isinstance(l, dict) and str(l.get("name", "")).strip() == dst_layer),
            None,
        )
        if not dst_layer_obj:
            continue
        dst_x_centers = _slot_centers_for(dst_layer_obj)
        used = occupied.setdefault(dst_layer, set())
        free_slots = [(idx, x) for idx, x in enumerate(dst_x_centers) if idx not in used]
        if not free_slots:
            continue
        best_idx, _ = min(free_slots, key=lambda kv: abs(kv[1] - src_x))
        assigned.setdefault(dst_layer, {})[dst_section] = best_idx
        used.add(best_idx)

    for layer in layers:
        if not isinstance(layer, dict):
            continue
        layer_name = str(layer.get("name", "")).strip()
        slot_map = assigned.get(layer_name, {})
        if not slot_map:
            continue
        sections = layer.get("sections") or []
        layer["sections"] = sorted(
            sections,
            key=lambda s: slot_map.get(str(s.get("title", "")).strip(), 9_999),
        )
    return architecture
