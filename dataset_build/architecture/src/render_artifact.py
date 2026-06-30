"""双轨渲染产物统一档案（v2.7 spec §6.3）。

每条 RenderArtifact 描述一轨的最终产物 + 校验 + 元信息。
frozen=True：构造后不可改，调用方拿到的是值对象。
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal


@dataclass(frozen=True)
class RenderArtifact:
    track: Literal["xml", "svg"]
    kind: Literal["drawio_xml", "svg"]
    text: str
    preview_svg_path: str | None     # XML 轨有；SVG 轨为 None
    metrics: Mapping[str, Any]       # duration_ms / byte_size / node_count（只读契约）
    validation: Mapping[str, Any]    # {hard_errors, soft_warnings, status}（只读契约）
    events_path: str                 # events.jsonl 的相对路径（无审计时为 ""）
