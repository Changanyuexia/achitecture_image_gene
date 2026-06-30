"""endpoint_map_builder：从已渲染的 draw.io XML 中读取 cell 几何 + 构建 endpoint 索引。

把 connection 端点（level=layer/section/item + layer/section/item 名）映射到 mxGraph cell id。
xml_connection_renderer 接收 architecture.json + XML，调用本模块得到 endpoint_map 后注入连线。
"""
from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RenderedCell:
    cell_id: str
    value: str
    x: float
    y: float
    width: float
    height: float

    @property
    def bottom(self) -> float:
        return self.y + self.height

    def contains(self, other: "RenderedCell") -> bool:
        return (
            self.x <= other.x + 1
            and self.y <= other.y + 1
            and self.x + self.width >= other.x + other.width - 1
            and self.y + self.height >= other.y + other.height - 1
        )


def read_rendered_cells(root_elem: ET.Element) -> list[RenderedCell]:
    cells: list[RenderedCell] = []
    for cell in root_elem.findall("mxCell"):
        if cell.get("vertex") != "1":
            continue
        geometry = cell.find("mxGeometry")
        if geometry is None:
            continue
        try:
            cells.append(
                RenderedCell(
                    cell_id=cell.get("id", ""),
                    value=str(cell.get("value", "") or "").strip(),
                    x=float(geometry.get("x", "0")),
                    y=float(geometry.get("y", "0")),
                    width=float(geometry.get("width", "0")),
                    height=float(geometry.get("height", "0")),
                )
            )
        except (TypeError, ValueError):
            continue
    return cells


def cell_by_id(cells: list[RenderedCell], cell_id: str) -> RenderedCell | None:
    for cell in cells:
        if cell.cell_id == cell_id:
            return cell
    return None


def build_endpoint_map(
    architecture: dict[str, Any],
    cells: list[RenderedCell],
) -> dict[tuple[str, ...], str]:
    """构建 (level, layer[, section[, item]]) → cell_id 索引。"""
    endpoint_map: dict[tuple[str, ...], str] = {}
    layers = architecture.get("layers") or []
    if not isinstance(layers, list):
        return endpoint_map

    previous_layer_bottom = -1.0
    for layer in layers:
        if not isinstance(layer, dict):
            continue
        layer_name = str(layer.get("name", "")).strip()
        if not layer_name:
            continue
        layer_label_cell = _pick_next_label_cell(cells, layer_name, previous_layer_bottom)
        if layer_label_cell is None:
            continue
        layer_cell = _pick_layer_container(cells, layer_label_cell) or layer_label_cell
        endpoint_map[("layer", layer_name)] = layer_cell.cell_id
        previous_layer_bottom = layer_cell.bottom

        sections = layer.get("sections") or []
        if not isinstance(sections, list):
            continue
        for section in sections:
            if not isinstance(section, dict):
                continue
            section_title = str(section.get("title", "")).strip()
            if not section_title:
                continue
            section_cell = _pick_cell_inside(cells, section_title, layer_cell)
            if section_cell is None:
                continue
            endpoint_map[("section", layer_name, section_title)] = section_cell.cell_id

            items = section.get("items") or []
            if not isinstance(items, list):
                continue
            for item in items:
                item_text = str(item).strip()
                if not item_text:
                    continue
                item_cell = _pick_cell_inside(cells, item_text, layer_cell)
                if item_cell is not None:
                    endpoint_map[("item", layer_name, section_title, item_text)] = item_cell.cell_id

    return endpoint_map


def resolve_endpoint_id(
    endpoint: Any,
    endpoint_map: dict[tuple[str, ...], str],
) -> str | None:
    if not isinstance(endpoint, dict):
        return None
    level = str(endpoint.get("level", "")).strip()
    layer = str(endpoint.get("layer", "")).strip()
    section = str(endpoint.get("section", "")).strip()
    item = str(endpoint.get("item", "")).strip()
    if level == "layer" and layer:
        return endpoint_map.get(("layer", layer))
    if level == "section" and layer and section:
        return endpoint_map.get(("section", layer, section))
    if level == "item" and layer and section and item:
        return endpoint_map.get(("item", layer, section, item))
    return None


def _pick_next_label_cell(
    cells: list[RenderedCell],
    value: str,
    previous_bottom: float,
) -> RenderedCell | None:
    value_key = _text_key(value)
    candidates = [
        cell
        for cell in cells
        if _text_key(cell.value) == value_key and cell.y >= previous_bottom - 1
    ]
    if not candidates:
        return None
    return min(candidates, key=lambda cell: (cell.y, cell.x))


def _pick_layer_container(cells: list[RenderedCell], label_cell: RenderedCell) -> RenderedCell | None:
    candidates = [
        cell
        for cell in cells
        if not cell.value
        and cell.y <= label_cell.y + 1
        and cell.bottom >= label_cell.bottom - 1
        and cell.width >= label_cell.width
        and cell.height >= label_cell.height
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda cell: cell.width * cell.height)


def _pick_cell_inside(
    cells: list[RenderedCell],
    value: str,
    container: RenderedCell,
) -> RenderedCell | None:
    value_key = _text_key(value)
    candidates = [
        cell
        for cell in cells
        if _text_key(cell.value) == value_key and container.contains(cell)
    ]
    if not candidates:
        return None
    return min(candidates, key=lambda cell: (cell.y, cell.x))


def _text_key(value: str) -> str:
    return re.sub(r"\s+", "", str(value or ""))
