"""Layout regularizer：实现 CLAUDE.md §7.5 提出的 JSON 抽取布局规整化约束。

目标：
1. 同 layer 内各 section 的 items 数量向众数 / 中位数对齐（避免一行长一行短）。
2. 优先把 items 数量调成偶数（更利于 2/4 列对称布局）。
3. 严禁生造业务条目；只允许"合并紧邻短项"和"孤项上提"两种保守动作；其余偏差只报告。

调用方：
    from layout_regularizer import normalize_items_for_layout
    report: dict = {}
    new_arch = normalize_items_for_layout(arch, report=report)

`report` 结构：
{
    "actions": [{"op": "merge_pair"|"lift_solo", "layer": str, "section": str, ...}],
    "warnings": [{"type": "arity_drift"|"odd_unresolved", ...}],
}
"""

from __future__ import annotations

import copy
import logging
from collections import Counter
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_MAX_ITEM_LEN_FOR_MERGE = 12
DEFAULT_MAX_MERGED_LEN = 32
DEFAULT_MIN_GROUP_SIZE_FOR_MODE = 2  # layer 至少 2 个 section 才做众数对齐


def normalize_items_for_layout(
    architecture: dict[str, Any],
    *,
    prefer_even: bool = True,
    alignment_strategy: str = "mode",  # mode | median | none
    enable_arity_alignment: bool = True,
    enable_pair_merging: bool = True,
    enable_solo_lift: bool = True,
    max_item_length_for_merge: int = DEFAULT_MAX_ITEM_LEN_FOR_MERGE,
    max_merged_length: int = DEFAULT_MAX_MERGED_LEN,
    report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if alignment_strategy not in {"mode", "median", "none"}:
        raise ValueError(f"alignment_strategy_invalid value={alignment_strategy!r}")

    new_arch = copy.deepcopy(architecture)
    actions: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    layers = new_arch.get("layers", []) or []
    for layer in layers:
        sections = layer.get("sections", []) or []
        if not sections:
            continue

        target = _resolve_layer_target_count(sections, strategy=alignment_strategy)
        for section in sections:
            items = section.get("items", []) or []
            if not isinstance(items, list):
                continue

            original_count = len(items)
            new_items = list(items)

            # Step 1: arity alignment — 把过长的 section 合并到 target，向下对齐
            if enable_arity_alignment and target is not None and target > 0 and len(new_items) > target and enable_pair_merging:
                new_items = _merge_down_to_target(
                    new_items,
                    target,
                    max_item_length_for_merge=max_item_length_for_merge,
                    max_merged_length=max_merged_length,
                    layer_name=layer.get("name", ""),
                    section_title=section.get("title", ""),
                    actions=actions,
                )

            # Step 2: prefer_even — 奇数 -> 偶数
            if prefer_even and len(new_items) % 2 == 1:
                if enable_pair_merging and len(new_items) >= 3:
                    candidate = _merge_one_adjacent_pair(
                        new_items,
                        max_item_length_for_merge=max_item_length_for_merge,
                        max_merged_length=max_merged_length,
                    )
                    if candidate is not None:
                        actions.append({
                            "op": "merge_pair_for_even",
                            "layer": layer.get("name", ""),
                            "section": section.get("title", ""),
                            "before_count": len(new_items),
                            "after_count": len(candidate),
                        })
                        new_items = candidate
                elif enable_solo_lift and len(new_items) == 1:
                    lifted_title = _lift_solo_into_title(section.get("title", ""), new_items[0])
                    if lifted_title:
                        actions.append({
                            "op": "lift_solo",
                            "layer": layer.get("name", ""),
                            "section_before": section.get("title", ""),
                            "section_after": lifted_title,
                            "lifted_item": new_items[0],
                        })
                        section["title"] = lifted_title
                        new_items = []

                if len(new_items) % 2 == 1:
                    warnings.append({
                        "type": "odd_unresolved",
                        "layer": layer.get("name", ""),
                        "section": section.get("title", ""),
                        "count": len(new_items),
                        "reason": "merge_or_lift_not_applicable",
                    })

            # Step 3: 报告对齐偏差（不做向上补全 — 那要生造）
            if enable_arity_alignment and target is not None and len(new_items) != target:
                warnings.append({
                    "type": "arity_drift",
                    "layer": layer.get("name", ""),
                    "section": section.get("title", ""),
                    "count": len(new_items),
                    "target": target,
                    "delta": len(new_items) - target,
                })

            section["items"] = new_items
            if len(new_items) != original_count:
                logger.debug(
                    "layout_regularizer_section_changed layer=%s section=%s before=%d after=%d",
                    layer.get("name", ""),
                    section.get("title", ""),
                    original_count,
                    len(new_items),
                )

    if report is not None:
        report.setdefault("actions", []).extend(actions)
        report.setdefault("warnings", []).extend(warnings)
        report.setdefault("summary", {
            "actions_count": len(actions),
            "warnings_count": len(warnings),
            "prefer_even": prefer_even,
            "alignment_strategy": alignment_strategy,
        })

    return new_arch


def _resolve_layer_target_count(sections: list[dict[str, Any]], *, strategy: str) -> int | None:
    if strategy == "none":
        return None
    counts = [len(section.get("items", []) or []) for section in sections]
    counts = [c for c in counts if c > 0]
    if len(counts) < DEFAULT_MIN_GROUP_SIZE_FOR_MODE:
        return None
    if strategy == "mode":
        mode_count, _freq = Counter(counts).most_common(1)[0]
        return mode_count
    if strategy == "median":
        ordered = sorted(counts)
        mid = len(ordered) // 2
        return ordered[mid] if len(ordered) % 2 == 1 else (ordered[mid - 1] + ordered[mid]) // 2
    return None


def _merge_down_to_target(
    items: list[str],
    target: int,
    *,
    max_item_length_for_merge: int,
    max_merged_length: int,
    layer_name: str,
    section_title: str,
    actions: list[dict[str, Any]],
) -> list[str]:
    """从 items 里反复挑出"最短的相邻一对"合并，直到长度 <= target。"""

    working = list(items)
    while len(working) > target:
        candidate = _merge_one_adjacent_pair(
            working,
            max_item_length_for_merge=max_item_length_for_merge,
            max_merged_length=max_merged_length,
        )
        if candidate is None or len(candidate) == len(working):
            break
        actions.append({
            "op": "merge_pair_align_target",
            "layer": layer_name,
            "section": section_title,
            "before_count": len(working),
            "after_count": len(candidate),
            "target": target,
        })
        working = candidate
    return working


def _merge_one_adjacent_pair(
    items: list[str],
    *,
    max_item_length_for_merge: int,
    max_merged_length: int,
) -> list[str] | None:
    """选最短的合法相邻一对合并；找不到合法对则返回 None。"""

    if len(items) < 2:
        return None

    best_index: int | None = None
    best_total_len = float("inf")
    for i in range(len(items) - 1):
        a, b = str(items[i]), str(items[i + 1])
        if len(a) > max_item_length_for_merge or len(b) > max_item_length_for_merge:
            continue
        merged_len = len(a) + len(b) + 1
        if merged_len > max_merged_length:
            continue
        total = len(a) + len(b)
        if total < best_total_len:
            best_total_len = total
            best_index = i

    if best_index is None:
        return None

    a = str(items[best_index])
    b = str(items[best_index + 1])
    merged = _format_merged_pair(a, b)
    new_items = list(items)
    new_items[best_index : best_index + 2] = [merged]
    return new_items


def _format_merged_pair(a: str, b: str) -> str:
    if "、" in a or "、" in b:
        return f"{a}、{b}"
    return f"{a}、{b}"


def _lift_solo_into_title(section_title: str, solo_item: str) -> str:
    title = str(section_title).strip()
    item = str(solo_item).strip()
    if not item:
        return title
    if not title:
        return item
    if item in title:
        return title
    return f"{title}（{item}）"
