"""SVG 渲染器注册表（v2.7 spec §6.3）。

P0c 最小版：所有 diagram_type 都走 direct_svg_renderer。
未来按 type 可注册更精细的 renderer（不动接口）。
"""
from __future__ import annotations

import logging
from typing import Callable

from direct_svg_renderer import render_architecture_to_svg

logger = logging.getLogger(__name__)

KNOWN_DIAGRAM_TYPES = (
    "总体架构图",
    "功能架构图",
    "数据架构图",
    "树型组成结构图",
    "技术架构图",
    "部署架构图",
    "系统/模块/功能组成结构图",
)


class SvgRendererRegistry:
    def __init__(self) -> None:
        self._renderers: dict[str, Callable[[dict], str]] = {}

    def register(self, diagram_type: str, renderer: Callable[[dict], str]) -> None:
        self._renderers[diagram_type] = renderer

    def render(self, architecture: dict) -> str:
        diagram_type = architecture.get("diagram_type", "")
        renderer = self._renderers.get(diagram_type)
        if renderer is None:
            logger.warning(
                "svg_renderer_registry_fallback diagram_type=%r 未注册，使用 direct_svg_renderer 兜底",
                diagram_type,
            )
            return render_architecture_to_svg(architecture)
        return renderer(architecture)


def build_default_registry() -> SvgRendererRegistry:
    registry = SvgRendererRegistry()
    for dtype in KNOWN_DIAGRAM_TYPES:
        registry.register(dtype, render_architecture_to_svg)
    return registry
