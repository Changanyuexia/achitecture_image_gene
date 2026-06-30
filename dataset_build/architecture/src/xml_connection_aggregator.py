"""连接汇集器：当同对 (src_section, dst_section) 下的 item→item 连接数 >= threshold，
合并为单条 section→section 连接。

Phase 1：threshold=2（行为对齐现 _collapse_item_connections）。
Phase 4：threshold=3（spec §4.5）。
"""
from __future__ import annotations

import logging
from collections import Counter
from typing import Any

logger = logging.getLogger(__name__)


def aggregate_connections(
    connections: list[dict[str, Any]],
    threshold: int = 2,
) -> list[dict[str, Any]]:
    """对 item→item 同对 section 的连接做汇集。

    保持 section→section、其他级别连接的顺序不变；item→item 同组连接按汇集策略合并。
    """
    if not isinstance(connections, list) or not connections:
        return list(connections) if isinstance(connections, list) else []

    grouped: dict[tuple[str, str, str, str], list[dict[str, Any]]] = {}
    passthrough: list[dict[str, Any]] = []
    for conn in connections:
        if not isinstance(conn, dict):
            continue
        src = conn.get("source")
        dst = conn.get("target")
        if not isinstance(src, dict) or not isinstance(dst, dict):
            passthrough.append(conn)
            continue
        src_level = str(src.get("level", "")).strip()
        dst_level = str(dst.get("level", "")).strip()
        if src_level != "item" or dst_level != "item":
            passthrough.append(conn)
            continue
        src_layer = str(src.get("layer", "")).strip()
        dst_layer = str(dst.get("layer", "")).strip()
        src_section = str(src.get("section", "")).strip()
        dst_section = str(dst.get("section", "")).strip()
        if not (src_section and dst_section):
            passthrough.append(conn)
            continue
        key = (src_layer, src_section, dst_layer, dst_section)
        grouped.setdefault(key, []).append(conn)

    collapsed: list[dict[str, Any]] = []
    for key, group in grouped.items():
        if len(group) >= threshold:
            collapsed.append(_make_section_level_connection(key, group))
        else:
            collapsed.extend(group)
    return passthrough + collapsed


def _make_section_level_connection(
    key: tuple[str, str, str, str],
    group: list[dict[str, Any]],
) -> dict[str, Any]:
    src_layer, src_section, dst_layer, dst_section = key
    relation_counter: Counter[str] = Counter(
        str(c.get("relation_type", "") or "").strip()
        for c in group
        if str(c.get("relation_type", "") or "").strip()
    )
    relation_type = relation_counter.most_common(1)[0][0] if relation_counter else ""
    # label 策略沿用旧 _collapse_item_connections 行为：first.label > first.note > relation_type
    # Phase 4 引入 ≥3 阈值时不改此处（保证 Phase 1 视觉不变；frequency mode 是 spec §4.5 的可选增强）
    label = (
        str(group[0].get("label", "") or "").strip()
        or str(group[0].get("note", "") or "").strip()
        or relation_type
    )
    return {
        "id": str(group[0].get("id", "section_connection")),
        "source": {"level": "section", "layer": src_layer, "section": src_section},
        "target": {"level": "section", "layer": dst_layer, "section": dst_section},
        "relation_type": relation_type,
        "label": label,
        "note": str(group[0].get("note", "") or ""),
    }
