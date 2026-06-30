"""LLM 修复候选门槛（spec §七 step ⑤，Codex 第七轮 #4 修正）。

规则：
- candidate hard 数 = 0         → 接受并立刻停止 retry（no_hard_left）
- candidate hard 数 ≤ previous  → 接受，继续下轮（hard_count_decreased）
- candidate hard 数 > previous  → 拒绝，保留 previous（hard_count_regressed）

注意：hard 数相等时归为"降低或持平"，仍接受；spec 原文"下降才接受"指的是
"不能增加"而非"必须严格单调减"——若 hard=0 已先行命中，stop 也会更早触发。
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RepairDecision:
    """evaluate() 的返回结果。

    属性
    ----
    accept : bool
        True → 用 candidate 替换 previous；False → 保留 previous。
    stop : bool
        True → 不再继续 retry（hard 已清零或已达上限，由调用方决定上限逻辑）。
    reason : str
        "no_hard_left" | "hard_count_decreased" | "hard_count_regressed"
    """

    accept: bool
    stop: bool
    reason: str


class RepairGate:
    """管理单次 pipeline run 内的 LLM 修复轮次与接受决策。

    参数
    ----
    max_rounds : int
        最多允许的修复轮数（默认 3）；当前 evaluate() 不强制检查，
        由外层循环负责计数并在达到上限时停止调用。
    """

    def __init__(self, *, max_rounds: int = 3) -> None:
        self.max_rounds = max_rounds
        self.round_index: int = 0

    def evaluate(self, previous: dict, candidate: dict) -> RepairDecision:
        """比较 previous 与 candidate 的 hard_errors 数量并作出接受决策。

        参数
        ----
        previous : dict
            当前已接受的校验结果，含 hard_errors 列表。
        candidate : dict
            LLM 修复后的候选校验结果，含 hard_errors 列表。

        返回
        ----
        RepairDecision
        """
        prev_hard_n = len(previous.get("hard_errors", []) or [])
        cand_hard_n = len(candidate.get("hard_errors", []) or [])
        self.round_index += 1

        logger.debug(
            "RepairGate round %d: prev_hard=%d cand_hard=%d",
            self.round_index,
            prev_hard_n,
            cand_hard_n,
        )

        # hard 全清零 → 立刻接受并停止
        if cand_hard_n == 0:
            logger.info("RepairGate: no hard errors left, stopping.")
            return RepairDecision(accept=True, stop=True, reason="no_hard_left")

        # hard 数量降低或持平 → 接受，继续下轮
        if cand_hard_n <= prev_hard_n:
            logger.info(
                "RepairGate: hard decreased %d → %d, accepting candidate.",
                prev_hard_n,
                cand_hard_n,
            )
            return RepairDecision(accept=True, stop=False, reason="hard_count_decreased")

        # hard 数量上升 → 拒绝
        logger.warning(
            "RepairGate: hard regressed %d → %d, rejecting candidate.",
            prev_hard_n,
            cand_hard_n,
        )
        return RepairDecision(accept=False, stop=False, reason="hard_count_regressed")
