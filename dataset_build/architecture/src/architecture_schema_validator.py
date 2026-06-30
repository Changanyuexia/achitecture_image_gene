"""architecture_schema_validator：纯 schema/structure 校验。

红线（spec §四 + §十 红线 19）：
1. 不读 markdown / 不调 LLM / 不引入 ground truth
2. semantic_errors / grounding_errors / extraction_gaps 永远返回 []
3. 输出严格匹配 validation_tiers.classify_validation_results 入参契约
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

_REQUIRED_TOP = ("title", "diagram_type", "orientation", "layout", "layers", "design_principles")
ITEM_MAX_CHARS = 30  # 与 leakage_validator 对齐


def validate_architecture(arch: dict) -> dict[str, list[Any]]:
    """纯 schema/structure 校验，返回 6 类 errors 兼容 validation_tiers。"""
    schema_errors: list[str] = []
    structure_errors: list[str] = []

    # 顶层字段缺失
    for field in _REQUIRED_TOP:
        if field not in arch:
            schema_errors.append(f"missing_required_field: {field}")

    # layout 类型
    layout = arch.get("layout")
    if layout is not None and not isinstance(layout, dict):
        schema_errors.append(f"wrong_type: layout expected dict got {type(layout).__name__}")

    # layers 类型与空集
    layers = arch.get("layers")
    if layers is not None:
        if not isinstance(layers, list):
            schema_errors.append(f"wrong_type: layers expected list got {type(layers).__name__}")
        elif len(layers) == 0:
            schema_errors.append("empty_layers")
        else:
            for li, layer in enumerate(layers):
                if not isinstance(layer, dict):
                    schema_errors.append(f"wrong_type: layer[{li}] expected dict got {type(layer).__name__}")
                    continue
                if "name" not in layer or not layer.get("name"):
                    schema_errors.append(f"layer_missing_name: layer[{li}]")
                if "sections" not in layer:
                    schema_errors.append(f"layer_missing_sections: layer[{li}]")

    # structure 校验（仅当 layers 是合法 list 时）
    if isinstance(layers, list):
        from collections import Counter
        endpoint_index: set[tuple[str, ...]] = set()
        for li, layer in enumerate(layers):
            if not isinstance(layer, dict):
                continue
            layer_name = layer.get("name", "")
            if layer_name:
                endpoint_index.add(("layer", str(layer_name)))
            sections = layer.get("sections")
            if not isinstance(sections, list):
                continue
            for si, section in enumerate(sections):
                if not isinstance(section, dict):
                    structure_errors.append(f"wrong_type: layer[{li}].section[{si}] expected dict")
                    continue
                section_title = section.get("title")
                if not section_title:
                    structure_errors.append(f"section_missing_title: layer[{li}].section[{si}]")
                elif section_title == layer_name:
                    structure_errors.append(f"section_title_equals_layer_name: layer[{li}].section[{si}]")
                else:
                    endpoint_index.add(("section", str(layer_name), str(section_title)))

                items = section.get("items")
                if items is None:
                    structure_errors.append(f"section_missing_items: layer[{li}].section[{si}]")
                    continue
                if not isinstance(items, list):
                    structure_errors.append(f"wrong_type: layer[{li}].section[{si}].items expected list")
                    continue

                # 逐项校验
                for ii, item in enumerate(items):
                    loc = f"layer[{li}].section[{si}].item[{ii}]"
                    if not isinstance(item, str):
                        structure_errors.append(f"item_not_string: {loc}")
                        continue
                    if section_title and item == section_title:
                        structure_errors.append(f"item_equals_section_title: {loc}")
                    if len(item) > ITEM_MAX_CHARS:
                        structure_errors.append(f"item_too_long: {loc} (length={len(item)})")
                    if section_title:
                        endpoint_index.add(("item", str(layer_name), str(section_title), item))

                # 同 section 内重复
                str_items = [it for it in items if isinstance(it, str)]
                for value, count in Counter(str_items).items():
                    if count > 1:
                        structure_errors.append(
                            f"duplicate_item: layer[{li}].section[{si}] '{value}' x{count}"
                        )

        connections = arch.get("connections", [])
        if connections is not None and not isinstance(connections, list):
            structure_errors.append("wrong_type: connections expected list")
        elif isinstance(connections, list):
            for ci, connection in enumerate(connections):
                if not isinstance(connection, dict):
                    structure_errors.append(f"wrong_type: connection[{ci}] expected dict")
                    continue
                conn_id = str(connection.get("id") or f"connection[{ci}]")
                source_level = _connection_endpoint_level(connection.get("source"))
                target_level = _connection_endpoint_level(connection.get("target"))
                if source_level not in {"layer", "section", "item"} or target_level not in {"layer", "section", "item"}:
                    structure_errors.append(f"connection_endpoint_level_unsupported: {conn_id}")
                elif source_level != target_level:
                    structure_errors.append(f"connection_mixed_endpoint_levels: {conn_id}")
                source_key = _connection_endpoint_key(connection.get("source"))
                target_key = _connection_endpoint_key(connection.get("target"))
                if source_key is None:
                    structure_errors.append(f"connection_source_invalid: {conn_id}")
                elif source_key not in endpoint_index:
                    structure_errors.append(f"connection_source_not_found: {conn_id}")
                if target_key is None:
                    structure_errors.append(f"connection_target_invalid: {conn_id}")
                elif target_key not in endpoint_index:
                    structure_errors.append(f"connection_target_not_found: {conn_id}")
                if source_key is not None and source_key == target_key:
                    structure_errors.append(f"connection_self_loop: {conn_id}")
                if not connection.get("relation_type"):
                    structure_errors.append(f"connection_missing_relation_type: {conn_id}")

    return {
        "parse_errors": [],
        "schema_errors": schema_errors,
        "structure_errors": structure_errors,
        "semantic_errors": [],
        "grounding_errors": [],
        "extraction_gaps": [],
    }


def _connection_endpoint_key(endpoint: Any) -> tuple[str, ...] | None:
    if not isinstance(endpoint, dict):
        return None
    level = str(endpoint.get("level", "")).strip()
    layer = str(endpoint.get("layer", "")).strip()
    section = str(endpoint.get("section", "")).strip()
    item = str(endpoint.get("item", "")).strip()
    if level == "layer" and layer:
        return ("layer", layer)
    if level == "section" and layer and section:
        return ("section", layer, section)
    if level == "item" and layer and section and item:
        return ("item", layer, section, item)
    return None


def _connection_endpoint_level(endpoint: Any) -> str:
    if not isinstance(endpoint, dict):
        return ""
    return str(endpoint.get("level", "")).strip()
