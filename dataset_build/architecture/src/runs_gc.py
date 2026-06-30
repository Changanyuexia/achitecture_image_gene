"""runs 目录历史 GC（v2.7 spec §4.5 / §5.1 #11）。

双条件触发：
- 数量超过 KEEP_LATEST_COUNT（50）→ 删最老的
- 单个目录 mtime 超过 KEEP_DAYS（7 天）→ 必删

仅处理 r_ 前缀目录（防误删用户其他文件）。
"""
from __future__ import annotations

import logging
import shutil
import time
from pathlib import Path

logger = logging.getLogger(__name__)

KEEP_LATEST_COUNT = 50
KEEP_DAYS = 7
RUN_DIR_PREFIX = "r_"


def gc_runs(parent: Path, *, no_gc: bool = False) -> list[str]:
    """对 parent 目录跑 GC，返回被删的子目录名列表。

    no_gc=True 时直接返回 []，便于 --no-gc 调试。
    """
    if no_gc:
        logger.info("runs_gc_skipped no_gc=True")
        return []

    if not parent.exists():
        return []

    candidates: list[Path] = [
        p for p in parent.iterdir()
        if p.is_dir() and p.name.startswith(RUN_DIR_PREFIX)
    ]
    if not candidates:
        return []

    # 按 mtime 倒序（最新优先）
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    cutoff = time.time() - KEEP_DAYS * 86400

    to_delete: list[Path] = []

    # 1. 超过 KEEP_LATEST_COUNT 的（按 mtime 老的）
    if len(candidates) > KEEP_LATEST_COUNT:
        to_delete.extend(candidates[KEEP_LATEST_COUNT:])

    # 2. 任何 mtime < cutoff 的（即使在 KEEP_LATEST_COUNT 内）
    for p in candidates[:KEEP_LATEST_COUNT]:
        if p.stat().st_mtime < cutoff:
            to_delete.append(p)

    deleted: list[str] = []
    for p in to_delete:
        try:
            shutil.rmtree(p)
            deleted.append(p.name)
            logger.info("runs_gc_deleted name=%s", p.name)
        except Exception as exc:
            logger.warning("runs_gc_delete_failed name=%s err=%s", p.name, exc)
    return deleted
