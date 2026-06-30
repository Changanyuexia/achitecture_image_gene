"""渲染器/编排器调用的 emit 接口（v2.7 spec §5.2 N3 + 红线 5/15/17）。

- 15 种 event_type 枚举严格校验
- seq 单调递增（线程不安全；CLI 单线程足够）
- payload 红线：禁止塞大块文本，超 1KB 抛 ValueError
- 默认 sink = NullSink（v2.7 红线 15）
"""
from __future__ import annotations

import datetime as dt
import json
from typing import Any

from event_sink import EventSink, NullSink

ALLOWED_EVENT_TYPES = frozenset({
    # 系统
    "heartbeat", "pipeline_completed", "pipeline_failed",
    # 阶段 I
    "stage1_started", "stage1_step_completed", "validation_failed",
    "repair_attempted", "stage1_completed",
    # 阶段 II
    "render_started", "layer_completed", "section_completed",
    "edge_completed", "snapshot_written", "render_completed", "render_failed",
})

MAX_PAYLOAD_BYTES = 1024  # v2.7 红线 5


class EventEmitter:
    def __init__(self, *, run_id: str, sink: EventSink | None = None) -> None:
        self.run_id = run_id
        self.sink = sink if sink is not None else NullSink()
        self._seq = 0

    def emit(self, *, track: str, event_type: str, payload: dict[str, Any] | None = None) -> int:
        if event_type not in ALLOWED_EVENT_TYPES:
            raise ValueError(
                f"unknown event_type: {event_type!r} "
                f"(允许 {sorted(ALLOWED_EVENT_TYPES)})"
            )
        payload_dict = payload or {}
        encoded = json.dumps(payload_dict, ensure_ascii=False)
        byte_len = len(encoded.encode("utf-8"))
        if byte_len > MAX_PAYLOAD_BYTES:
            raise ValueError(
                f"payload too large: {byte_len} bytes > {MAX_PAYLOAD_BYTES}"
            )
        self._seq += 1
        event = {
            "run_id": self.run_id,
            "seq": self._seq,
            "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
            "track": track,
            "event_type": event_type,
            "payload": payload_dict,
        }
        self.sink.write(event)
        return self._seq

    @property
    def current_seq(self) -> int:
        return self._seq
