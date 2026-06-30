"""校验结果分级 hard/soft（spec §七 step ④，按 Codex 第七轮 #5 修正：按错误细分而非按大类）。

hard：parse / schema / structure / 关键 grounding（缺 layer / 缺 section / under_extracted）
soft：unexpected_items / 低重合度 / template_alignment / 弱语义噪声
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

# 关键 grounding 前缀 → 归 hard
HARD_GROUNDING_PREFIXES = frozenset({
    "missing_layer",
    "missing_section",
    "under_extracted",
    "missing_rendered_item",
})


def classify_validation_results(raw: dict[str, list[Any]]) -> dict:
    """把六类原始校验结果转成 {hard_errors, soft_warnings}。

    每条 error 标准化为 {category, msg, source}。

    参数
    ----
    raw : dict
        必须包含以下键（可缺失，缺失时按空列表处理）：
        parse_errors, schema_errors, structure_errors,
        semantic_errors, grounding_errors, extraction_gaps

    返回
    ----
    dict，含 hard_errors（list）与 soft_warnings（list）。
    """
    hard: list[dict] = []
    soft: list[dict] = []

    # parse / schema / structure → 全部归 hard
    for cat in ("parse_errors", "schema_errors", "structure_errors"):
        for e in raw.get(cat, []) or []:
            hard.append({"category": cat, "msg": str(e), "source": "validator"})
            logger.debug("hard [%s]: %s", cat, e)

    # semantic_errors → soft（弱语义噪声，不阻止继续）
    for e in raw.get("semantic_errors", []) or []:
        soft.append({"category": "semantic", "msg": str(e), "source": "validator"})
        logger.debug("soft [semantic]: %s", e)

    # grounding_errors → 按前缀拆 hard/soft
    for e in raw.get("grounding_errors", []) or []:
        e_str = str(e)
        is_hard = any(e_str.startswith(p) for p in HARD_GROUNDING_PREFIXES)
        target = hard if is_hard else soft
        cat = "grounding"
        target.append({"category": cat, "msg": e_str, "source": "validator"})
        logger.debug("%s [%s]: %s", "hard" if is_hard else "soft", cat, e_str)

    # extraction_gaps → 大部分 soft，但含 hard prefix 时升为 hard
    for e in raw.get("extraction_gaps", []) or []:
        e_str = str(e)
        is_hard = any(e_str.startswith(p) for p in HARD_GROUNDING_PREFIXES)
        target = hard if is_hard else soft
        cat = "extraction_gap"
        target.append({"category": cat, "msg": e_str, "source": "validator"})
        logger.debug("%s [%s]: %s", "hard" if is_hard else "soft", cat, e_str)

    logger.info(
        "classify_validation_results: hard=%d soft=%d",
        len(hard),
        len(soft),
    )
    return {"hard_errors": hard, "soft_warnings": soft}
