"""事件 sink 抽象（v2.7 spec §5.2 N3）。

三种实现：FileSink / StdoutSink / NullSink。
build_sink(kind) 工厂方法分发。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Protocol


class EventSink(Protocol):
    def write(self, event: dict) -> None: ...


class FileSink:
    def __init__(self, events_path: Path) -> None:
        self._events_path = events_path
        self._dir_ensured = False

    def write(self, event: dict) -> None:
        if not self._dir_ensured:
            self._events_path.parent.mkdir(parents=True, exist_ok=True)
            self._dir_ensured = True
        with self._events_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")


class StdoutSink:
    def write(self, event: dict) -> None:
        sys.stdout.write(json.dumps(event, ensure_ascii=False) + "\n")
        sys.stdout.flush()


class NullSink:
    def write(self, event: dict) -> None:
        pass


def build_sink(kind: str, *, events_path: Path | None = None) -> EventSink:
    if kind == "file":
        if events_path is None:
            raise ValueError("file sink requires events_path")
        return FileSink(events_path)
    if kind == "stdout":
        return StdoutSink()
    if kind == "null":
        return NullSink()
    raise ValueError(f"unknown sink kind: {kind!r}")
