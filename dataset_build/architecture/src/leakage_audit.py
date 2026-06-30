"""leakage_audit：阶段 I 末态对 architecture.json 跑泄漏审计。

audit-only（spec §五 + §十 红线 22）：
- 命中只记录到 leakage_hits[]
- 不升 hard / 不触发 repair / 不影响 status
- 基于 repair 闭环结束后的最终 normalized 跑一次（不在闭环内重跑）
"""
from __future__ import annotations

import json
import logging
from typing import Any

from leakage_validator import validate_leakage

logger = logging.getLogger(__name__)


def run_leakage_audit(arch: dict[str, Any]) -> list[dict[str, Any]]:
    """对 normalized architecture.json 跑泄漏审计，返回 leakage_hits 列表。"""
    hits: list[dict[str, Any]] = []

    # per item 校验（context="item"，启用 length > 30 限制）
    for li, layer in enumerate(arch.get("layers", []) or []):
        if not isinstance(layer, dict):
            continue
        for si, section in enumerate(layer.get("sections", []) or []):
            if not isinstance(section, dict):
                continue
            for ii, item in enumerate(section.get("items", []) or []):
                if not isinstance(item, str):
                    continue  # 非 str 已被 schema_validator 报 hard
                result = validate_leakage(item, context="item")
                if not result.valid:
                    for f in result.findings:
                        hits.append({
                            "category": f.category,
                            "snippet": f.snippet,
                            "reason": f.reason,
                            "location": f"layer[{li}].section[{si}].item[{ii}]",
                        })

    # 全文 general 校验（拦项目特征词）
    arch_json_text = json.dumps(arch, ensure_ascii=False)
    general_result = validate_leakage(arch_json_text, context="general")
    for f in general_result.findings:
        hits.append({
            "category": f.category,
            "snippet": f.snippet,
            "reason": f.reason,
            "location": "<general>",
        })

    logger.info("run_leakage_audit: %d hits", len(hits))
    return hits
