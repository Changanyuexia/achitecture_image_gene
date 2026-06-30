"""RendererRegistry：把 diagram_type -> renderer 的映射从硬编码 if/elif
（architecture_pipeline.py:1175 generate_drawio_xml_from_architecture_json）
改造为可注册、可扩展的注册表。

- 任意新图类型通过 `registry.register(RendererSpec(...))` 接入，**不需修改** 3390 行单文件。
- 默认注册表通过 `build_default_registry()` 返回，对应五类架构图 + 部署架构图，
  全部最终复用 architecture_pipeline.py 既有渲染函数。
- 找不到 diagram_type 时 fallback 到 legacy_dispatch，保留旧分发兼容。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable
from connection_aware_layout import order_architecture_for_connections
from xml_connection_renderer import inject_connections_into_drawio_xml

logger = logging.getLogger(__name__)

# Renderer 函数签名：输入 architecture dict，返回 draw.io XML 字符串。
RendererFn = Callable[[dict[str, Any]], str]


@dataclass(frozen=True)
class RendererSpec:
    name: str
    diagram_types: tuple[str, ...]
    render: RendererFn
    description: str = ""

    def matches(self, diagram_type: str) -> bool:
        return diagram_type in self.diagram_types


class RendererRegistry:
    """Renderer 注册表。线程不安全；当前 pipeline 单线程使用即可。"""

    def __init__(self, *, fallback: RendererFn | None = None) -> None:
        self._specs: list[RendererSpec] = []
        self._fallback = fallback

    def register(self, spec: RendererSpec) -> None:
        for existing in self._specs:
            overlap = set(spec.diagram_types) & set(existing.diagram_types)
            if overlap:
                logger.warning(
                    "renderer_registry_overlap_replacing diagram_types=%s old_renderer=%s new_renderer=%s",
                    sorted(overlap),
                    existing.name,
                    spec.name,
                )
        self._specs.append(spec)

    def set_fallback(self, fallback: RendererFn) -> None:
        self._fallback = fallback

    def find(self, diagram_type: str) -> RendererSpec | None:
        # 后注册的优先（允许调用方覆盖默认 registry 的 spec）。
        for spec in reversed(self._specs):
            if spec.matches(diagram_type):
                return spec
        return None

    def render(self, architecture: dict[str, Any]) -> str:
        architecture = order_architecture_for_connections(architecture)
        diagram_type = str(architecture.get("diagram_type", "")).strip()
        spec = self.find(diagram_type)
        if spec is not None:
            logger.info("renderer_registry_dispatch diagram_type=%s renderer=%s", diagram_type, spec.name)
            return inject_connections_into_drawio_xml(architecture, spec.render(architecture))
        if self._fallback is not None:
            logger.warning(
                "renderer_registry_fallback diagram_type=%s registered=%s",
                diagram_type,
                [s.name for s in self._specs],
            )
            return inject_connections_into_drawio_xml(architecture, self._fallback(architecture))
        raise LookupError(
            f"no_renderer_for_diagram_type diagram_type={diagram_type!r} registered={[s.name for s in self._specs]}"
        )

    def registered_diagram_types(self) -> list[str]:
        result: list[str] = []
        for spec in self._specs:
            result.extend(spec.diagram_types)
        return result


def build_default_registry() -> RendererRegistry:
    """构建对应当前 5 类架构图 + 部署架构图的默认 registry。

    所有 renderer 都直接复用 architecture_pipeline.py 中已有的私有/公开函数；
    找不到的 diagram_type 回退到 legacy `generate_drawio_xml_from_architecture_json`
    （它会做自己的 fallthrough 兼容旧行为）。
    """

    # 延迟导入避免循环依赖。
    from architecture_pipeline import (  # noqa: WPS433 — runtime import by design
        _generate_banded_drawio_xml,
        _generate_technical_drawio_xml,
        _generate_tree_composition_drawio_xml,
        generate_drawio_xml_from_architecture_json,
    )

    registry = RendererRegistry(fallback=generate_drawio_xml_from_architecture_json)

    registry.register(
        RendererSpec(
            name="tree_composition",
            diagram_types=("树型组成结构图", "系统/模块/功能组成结构图"),
            render=_generate_tree_composition_drawio_xml,
            description="树/组成结构：单根 + 多级模块/功能挂载。",
        )
    )
    registry.register(
        RendererSpec(
            name="technical_layered",
            diagram_types=("技术架构图",),
            render=_generate_technical_drawio_xml,
            description="技术分层：横向 layer + 内部 section 卡片。",
        )
    )
    registry.register(
        RendererSpec(
            name="deployment_banded",
            diagram_types=("部署架构图",),
            render=lambda architecture: _generate_banded_drawio_xml(architecture, diagram_type="部署架构图"),
            description="部署架构：banded 横向部署条带。",
        )
    )

    # 总体 / 功能 / 数据：架构语义同 hierarchical layered。
    # TD-1 修复：替换 architecture_pipeline.generate_drawio_xml_from_architecture_json 为
    # overall_layered_renderer.generate_overall_layered_drawio_xml，修最后一层压线 bug
    # （architecture_pipeline._estimate_layer_height vs _layout_sections 对 "基础支撑层"
    # 的 column 上限不一致，estimate 按 8 列、layout 按 3 列 → layer rect 给小了 27~171px）。
    from overall_layered_renderer import generate_overall_layered_drawio_xml  # noqa: WPS433

    registry.register(
        RendererSpec(
            name="overall_layered_safe",
            diagram_types=("总体架构图", "功能架构图", "数据架构图"),
            render=generate_overall_layered_drawio_xml,
            description="通用分层架构 (TD-1 safe version)：layer height 按 ≤3 列算，避免最后一层压线。",
        )
    )

    return registry
