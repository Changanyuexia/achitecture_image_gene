"""双轨调度（v2.7 spec §3 + 红线 14）。

asyncio.gather 并行跑两轨；单轨异常不阻塞另一轨。
失败时返回带 status=failed 的 RenderArtifact，不抛。
"""
from __future__ import annotations

import asyncio
import logging
import traceback
from typing import Any, Awaitable, Callable, Literal

from render_artifact import RenderArtifact

logger = logging.getLogger(__name__)

Renderer = Callable[[dict, dict], Awaitable[RenderArtifact]]


class RenderTrack:
    def __init__(self, *, xml_renderer: Renderer, svg_renderer: Renderer) -> None:
        self.xml_renderer = xml_renderer
        self.svg_renderer = svg_renderer

    async def run(
        self,
        architecture: dict[str, Any],
        *,
        style_config: dict[str, Any],
    ) -> list[RenderArtifact]:
        """并行跑双轨，返回 [xml_artifact, svg_artifact]，顺序固定。"""
        results = await asyncio.gather(
            self._safe(self.xml_renderer, architecture, style_config, track="xml"),
            self._safe(self.svg_renderer, architecture, style_config, track="svg"),
        )
        return list(results)

    async def _safe(
        self,
        renderer: Renderer,
        arch: dict,
        style: dict,
        *,
        track: Literal["xml", "svg"],
    ) -> RenderArtifact:
        try:
            return await renderer(arch, style)
        except Exception as exc:
            logger.error("render_track_failed track=%s err=%s", track, exc)
            return RenderArtifact(
                track=track,
                kind="drawio_xml" if track == "xml" else "svg",
                text="",
                preview_svg_path=None,
                metrics={"duration_ms": 0, "error": str(exc)},
                validation={
                    "hard_errors": [{
                        "category": "renderer_crash",
                        "msg": str(exc),
                        "traceback": traceback.format_exc(),
                    }],
                    "soft_warnings": [],
                    "status": "failed",
                },
                events_path="",
            )
