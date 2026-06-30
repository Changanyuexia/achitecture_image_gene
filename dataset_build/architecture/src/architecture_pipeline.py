from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Any

from architecture_normalizer import filter_flow_semantic_connections

KNOWN_LAYER_NAMES = ["能力生成层", "服务供给层", "网络互联层", "资源要素层", "基础支撑层"]
MAX_RECOMMENDED_LAYER_COUNT = 15
NOISE_ITEM_PATTERNS = [
    r"^以及",
    r"^其中",
    r"^包括",
    r"^包含",
    r"^提供",
    r"^实现",
    r"^支持",
    r"^确保",
]
PROPERTY_LIKE_ITEMS = {"统一管理", "智能调用"}
SECTION_TYPE_HINTS = (
    "分系统",
    "服务群",
    "服务",
    "资源",
    "模型",
    "接口",
    "基础设施",
    "通信",
    "治理",
    "数据",
    "技术",
    "组件",
    "模块",
    "平台",
    "环境",
    "协议",
    "入口",
    "认证",
    "存储",
    "安全",
    "网关",
    "引擎",
    "规范",
    "集成",
)


LAYER_STYLE_MAP: dict[str, dict[str, str]] = {
    "能力生成层": {
        "border": "#b85450",
        "label_fill": "#f8cecc",
        "label_stroke": "#b85450",
        "section_fill": "#f8cecc",
        "section_stroke": "#d47b78",
        "card_fill": "#f8cecc",
        "card_stroke": "#d47b78",
    },
    "服务供给层": {
        "border": "#82b366",
        "label_fill": "#d5e8d4",
        "label_stroke": "#82b366",
        "section_fill": "#d5e8d4",
        "section_stroke": "#82b366",
        "card_fill": "#b9f6b0",
        "card_stroke": "#579b57",
    },
    "网络互联层": {
        "border": "#9673a6",
        "label_fill": "#e1d5e7",
        "label_stroke": "#9673a6",
        "section_fill": "#e1d5e7",
        "section_stroke": "#9673a6",
        "card_fill": "#e1d5e7",
        "card_stroke": "#9673a6",
    },
    "资源要素层": {
        "border": "#d6b656",
        "label_fill": "#fff2cc",
        "label_stroke": "#d6b656",
        "section_fill": "#ffd966",
        "section_stroke": "#d6b656",
        "card_fill": "#ffe599",
        "card_stroke": "#d6b656",
    },
    "基础支撑层": {
        "border": "#666666",
        "label_fill": "#eeeeee",
        "label_stroke": "#666666",
        "section_fill": "#eeeeee",
        "section_stroke": "#666666",
        "card_fill": "#eeeeee",
        "card_stroke": "#666666",
    },
}

DIAGRAM_TYPE_STYLE_MAP: dict[str, list[dict[str, str]]] = {
    "功能架构图": [
        {
            "border": "#6c8ebf",
            "label_fill": "#d9e8fb",
            "label_stroke": "#000000",
            "section_fill": "#d9e8fb",
            "section_stroke": "#6c8ebf",
            "card_fill": "#ffffff",
            "card_stroke": "#6c8ebf",
        },
        {
            "border": "#6aa84f",
            "label_fill": "#eaf7e7",
            "label_stroke": "#000000",
            "section_fill": "#d5f5d1",
            "section_stroke": "#6aa84f",
            "card_fill": "#ffffff",
            "card_stroke": "#6aa84f",
        },
        {
            "border": "#d79b00",
            "label_fill": "#fff0dd",
            "label_stroke": "#000000",
            "section_fill": "#ffe6cc",
            "section_stroke": "#d79b00",
            "card_fill": "#ffffff",
            "card_stroke": "#d79b00",
        },
        {
            "border": "#8e44ad",
            "label_fill": "#f2e6fb",
            "label_stroke": "#000000",
            "section_fill": "#eed7f7",
            "section_stroke": "#8e44ad",
            "card_fill": "#ffffff",
            "card_stroke": "#8e44ad",
        },
    ],
    "技术架构图": [
        {
            "border": "#6c8ebf",
            "label_fill": "#dae8fc",
            "label_stroke": "#6c8ebf",
            "section_fill": "#dae8fc",
            "section_stroke": "#6c8ebf",
            "card_fill": "#d9eaf7",
            "card_stroke": "#5b86b8",
        },
        {
            "border": "#d79b00",
            "label_fill": "#ffe6cc",
            "label_stroke": "#d79b00",
            "section_fill": "#ffe6cc",
            "section_stroke": "#d79b00",
            "card_fill": "#ffe6cc",
            "card_stroke": "#d79b00",
        },
        {
            "border": "#6aa84f",
            "label_fill": "#d5f5d1",
            "label_stroke": "#6aa84f",
            "section_fill": "#cdecc8",
            "section_stroke": "#4caf50",
            "card_fill": "#b7e1b0",
            "card_stroke": "#6aa84f",
        },
        {
            "border": "#8e44ad",
            "label_fill": "#eed7f7",
            "label_stroke": "#8e44ad",
            "section_fill": "#e5c8f3",
            "section_stroke": "#8e44ad",
            "card_fill": "#d9b3ef",
            "card_stroke": "#8e44ad",
        },
        {
            "border": "#00acc1",
            "label_fill": "#eafcff",
            "label_stroke": "#00acc1",
            "section_fill": "#bfefff",
            "section_stroke": "#00acc1",
            "card_fill": "#bfefff",
            "card_stroke": "#00acc1",
        },
    ],
    "数据架构图": [
        {
            "border": "#6c8ebf",
            "label_fill": "#eaf3ff",
            "label_stroke": "#0070c0",
            "section_fill": "#dae8fc",
            "section_stroke": "#6c8ebf",
            "card_fill": "#dae8fc",
            "card_stroke": "#6c8ebf",
        },
        {
            "border": "#6aa84f",
            "label_fill": "#ecfff0",
            "label_stroke": "#4caf50",
            "section_fill": "#d5f5d1",
            "section_stroke": "#6aa84f",
            "card_fill": "#d5f5d1",
            "card_stroke": "#6aa84f",
        },
        {
            "border": "#d79b00",
            "label_fill": "#fff4e8",
            "label_stroke": "#ff8c00",
            "section_fill": "#fff0dd",
            "section_stroke": "#d79b00",
            "card_fill": "#ffe6cc",
            "card_stroke": "#d79b00",
        },
        {
            "border": "#8e44ad",
            "label_fill": "#f7efff",
            "label_stroke": "#8000c8",
            "section_fill": "#f2e6fb",
            "section_stroke": "#8e44ad",
            "card_fill": "#eed7f7",
            "card_stroke": "#8e44ad",
        },
        {
            "border": "#c0504d",
            "label_fill": "#fff0f0",
            "label_stroke": "#c00000",
            "section_fill": "#ffe5e5",
            "section_stroke": "#c0504d",
            "card_fill": "#ffe5e5",
            "card_stroke": "#c0504d",
        },
        {
            "border": "#7f7f7f",
            "label_fill": "#efefef",
            "label_stroke": "#7f7f7f",
            "section_fill": "#e6e6e6",
            "section_stroke": "#7f7f7f",
            "card_fill": "#efefef",
            "card_stroke": "#7f7f7f",
        },
        {
            "border": "#f4b400",
            "label_fill": "#fff8db",
            "label_stroke": "#f4b400",
            "section_fill": "#fff8db",
            "section_stroke": "#f4b400",
            "card_fill": "#f4e27d",
            "card_stroke": "#d6b656",
        },
    ],
    "部署架构图": [
        {
            "border": "#7f7f7f",
            "label_fill": "#eeeeee",
            "label_stroke": "#7f7f7f",
            "section_fill": "#eeeeee",
            "section_stroke": "#7f7f7f",
            "card_fill": "#f2f2f2",
            "card_stroke": "#666666",
        },
        {
            "border": "#9e7c45",
            "label_fill": "#fff2cc",
            "label_stroke": "#bf9000",
            "section_fill": "#fff2cc",
            "section_stroke": "#bf9000",
            "card_fill": "#ffe599",
            "card_stroke": "#bf9000",
        },
    ],
}

EXTENDED_SECTION_STYLE_PALETTE: list[dict[str, str]] = [
    {"border": "#6c8ebf", "label_fill": "#d9e8fb", "label_stroke": "#6c8ebf", "section_fill": "#d9e8fb", "section_stroke": "#6c8ebf", "card_fill": "#edf5ff", "card_stroke": "#5b86b8"},
    {"border": "#82b366", "label_fill": "#d5e8d4", "label_stroke": "#82b366", "section_fill": "#d5e8d4", "section_stroke": "#82b366", "card_fill": "#eaf7e7", "card_stroke": "#6aa84f"},
    {"border": "#d79b00", "label_fill": "#ffe6cc", "label_stroke": "#d79b00", "section_fill": "#ffe6cc", "section_stroke": "#d79b00", "card_fill": "#fff1dc", "card_stroke": "#d79b00"},
    {"border": "#9673a6", "label_fill": "#e1d5e7", "label_stroke": "#9673a6", "section_fill": "#e1d5e7", "section_stroke": "#9673a6", "card_fill": "#f2e9f7", "card_stroke": "#8e44ad"},
    {"border": "#00acc1", "label_fill": "#d5f5ff", "label_stroke": "#00acc1", "section_fill": "#d5f5ff", "section_stroke": "#00acc1", "card_fill": "#e8fbff", "card_stroke": "#00acc1"},
    {"border": "#c0504d", "label_fill": "#f8cecc", "label_stroke": "#c0504d", "section_fill": "#f8cecc", "section_stroke": "#c0504d", "card_fill": "#fff0f0", "card_stroke": "#c0504d"},
    {"border": "#bf9000", "label_fill": "#fff2cc", "label_stroke": "#bf9000", "section_fill": "#fff2cc", "section_stroke": "#bf9000", "card_fill": "#fff8db", "card_stroke": "#bf9000"},
    {"border": "#3d85c6", "label_fill": "#cfe2f3", "label_stroke": "#3d85c6", "section_fill": "#cfe2f3", "section_stroke": "#3d85c6", "card_fill": "#eaf4ff", "card_stroke": "#3d85c6"},
    {"border": "#45818e", "label_fill": "#d0e0e3", "label_stroke": "#45818e", "section_fill": "#d0e0e3", "section_stroke": "#45818e", "card_fill": "#edf7f8", "card_stroke": "#45818e"},
    {"border": "#674ea7", "label_fill": "#d9d2e9", "label_stroke": "#674ea7", "section_fill": "#d9d2e9", "section_stroke": "#674ea7", "card_fill": "#f0ecfa", "card_stroke": "#674ea7"},
    {"border": "#a64d79", "label_fill": "#ead1dc", "label_stroke": "#a64d79", "section_fill": "#ead1dc", "section_stroke": "#a64d79", "card_fill": "#faedf4", "card_stroke": "#a64d79"},
    {"border": "#e69138", "label_fill": "#fce5cd", "label_stroke": "#e69138", "section_fill": "#fce5cd", "section_stroke": "#e69138", "card_fill": "#fff3e6", "card_stroke": "#e69138"},
    {"border": "#93c47d", "label_fill": "#d9ead3", "label_stroke": "#93c47d", "section_fill": "#d9ead3", "section_stroke": "#93c47d", "card_fill": "#f0faec", "card_stroke": "#93c47d"},
    {"border": "#76a5af", "label_fill": "#d9eadf", "label_stroke": "#76a5af", "section_fill": "#d9eadf", "section_stroke": "#76a5af", "card_fill": "#effaf4", "card_stroke": "#76a5af"},
    {"border": "#8e7cc3", "label_fill": "#d9d2e9", "label_stroke": "#8e7cc3", "section_fill": "#d9d2e9", "section_stroke": "#8e7cc3", "card_fill": "#f2effb", "card_stroke": "#8e7cc3"},
    {"border": "#cc0000", "label_fill": "#f4cccc", "label_stroke": "#cc0000", "section_fill": "#f4cccc", "section_stroke": "#cc0000", "card_fill": "#fff0f0", "card_stroke": "#cc0000"},
    {"border": "#38761d", "label_fill": "#d9ead3", "label_stroke": "#38761d", "section_fill": "#d9ead3", "section_stroke": "#38761d", "card_fill": "#eef8e8", "card_stroke": "#38761d"},
    {"border": "#7f7f7f", "label_fill": "#eeeeee", "label_stroke": "#7f7f7f", "section_fill": "#eeeeee", "section_stroke": "#7f7f7f", "card_fill": "#f7f7f7", "card_stroke": "#7f7f7f"},
]


@dataclass
class ArchitectureSection:
    title: str
    description: str = ""
    items: list[str] = field(default_factory=list)
    section_type: str = "module"

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "description": self.description,
            "items": self.items,
            "section_type": self.section_type,
        }


@dataclass
class ArchitectureLayer:
    name: str
    description: str = ""
    sections: list[ArchitectureSection] = field(default_factory=list)
    layer_type: str = "generic"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "layer_type": self.layer_type,
            "sections": [section.to_dict() for section in self.sections],
        }


@dataclass
class SectionExtractionGap:
    layer_name: str
    section_title: str
    section_body: str
    current_items: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "layer_name": self.layer_name,
            "section_title": self.section_title,
            "section_body": self.section_body,
            "current_items": self.current_items,
            "reasons": self.reasons,
        }


def extract_architecture_json_from_markdown(markdown_text: str, diagram_type: str | None = None) -> dict[str, Any]:
    return extract_architecture_rule_based(markdown_text, diagram_type)


def extract_architecture_rule_based(markdown_text: str, diagram_type: str | None = None) -> dict[str, Any]:
    normalized = _normalize_markdown(markdown_text)
    title = _infer_title(normalized)
    layers = _extract_layers(normalized)
    architecture = {
        "title": title,
        "diagram_type": diagram_type or _infer_diagram_type(normalized, title),
        "orientation": "vertical_layers",
        "layout": {
            "layer_order": [layer.name for layer in layers],
            "show_right_banner": False,
            "right_banner_text": "",
            "side_labels": [],
            "cross_layer_labels": [],
        },
        "layers": [layer.to_dict() for layer in layers],
    }
    return normalize_architecture_json(architecture)


def extract_architecture_json_until_valid(
    markdown_text: str,
    diagram_type: str | None = None,
    max_rounds: int = 3,
) -> dict[str, Any]:
    architecture = extract_architecture_rule_based(markdown_text, diagram_type)
    last_signature = ""
    for _ in range(max_rounds):
        architecture = repair_architecture_json(architecture)
        structure_errors = validate_architecture_json(architecture)
        semantic_errors = validate_architecture_semantics(architecture)
        signature = json.dumps(architecture, ensure_ascii=False, sort_keys=True)
        if not structure_errors and not semantic_errors:
            return architecture
        if signature == last_signature:
            return architecture
        last_signature = signature
    return architecture


def normalize_architecture_json(data: dict[str, Any]) -> dict[str, Any]:
    normalized_layers: list[dict[str, Any]] = []
    for layer in data.get("layers", []):
        layer_name = str(layer.get("name", "")).strip()
        sections: list[dict[str, Any]] = []
        for section in layer.get("sections", []):
            items = []
            for item in section.get("items", []):
                value = _normalize_item_text(item)
                if value and value not in items:
                    items.append(value)
            sections.append(
                {
                    "title": _normalize_text(section.get("title", "")),
                    "description": _normalize_text(section.get("description", "")),
                    "section_type": section.get("section_type", "module") or "module",
                    "items": items,
                }
            )
        normalized_layers.append(
            {
                "name": layer_name,
                "description": _normalize_text(layer.get("description", "")),
                "layer_type": layer.get("layer_type", "generic") or "generic",
                "sections": sections,
            }
        )
    return {
        "title": _normalize_text(data.get("title", "架构图")),
        "diagram_type": _normalize_text(data.get("diagram_type", "技术架构图")),
        "orientation": data.get("orientation", "vertical_layers") or "vertical_layers",
        "layout": {
            "layer_order": [layer["name"] for layer in normalized_layers],
            "show_right_banner": bool(data.get("layout", {}).get("show_right_banner", False)),
            "right_banner_text": _normalize_text(data.get("layout", {}).get("right_banner_text", "")),
            "side_labels": [_normalize_text(label) for label in data.get("layout", {}).get("side_labels", []) if _normalize_text(label)],
            "cross_layer_labels": [
                _normalize_text(label)
                for label in data.get("layout", {}).get("cross_layer_labels", [])
                if _normalize_text(label)
            ],
        },
        "layers": normalized_layers,
        "connections": _normalize_connections(data.get("connections", [])),
        "design_principles": data.get("design_principles", []) if isinstance(data.get("design_principles", []), list) else [],
    }


def _normalize_connections(raw_connections: Any) -> list[dict[str, Any]]:
    raw_connections = filter_flow_semantic_connections(raw_connections)
    if not isinstance(raw_connections, list):
        return []
    connections: list[dict[str, Any]] = []
    for index, connection in enumerate(raw_connections):
        if not isinstance(connection, dict):
            continue
        normalized = {
            "id": _normalize_text(connection.get("id", f"c{index + 1}")) or f"c{index + 1}",
            "source": _normalize_connection_endpoint(connection.get("source")),
            "target": _normalize_connection_endpoint(connection.get("target")),
            "relation_type": _normalize_text(connection.get("relation_type", "")),
            "label": _normalize_text(connection.get("label", "")),
            "note": _normalize_text(connection.get("note", "")),
        }
        connections.append(normalized)
    return connections


def _normalize_connection_endpoint(endpoint: Any) -> dict[str, str]:
    if not isinstance(endpoint, dict):
        return {"level": "", "layer": "", "section": "", "item": ""}
    return {
        "level": _normalize_text(endpoint.get("level", "")),
        "layer": _normalize_text(endpoint.get("layer", "")),
        "section": _normalize_text(endpoint.get("section", "")),
        "item": _normalize_text(endpoint.get("item", "")),
    }


def extract_architecture_source_map(markdown_text: str) -> dict[str, Any]:
    normalized = _normalize_markdown(markdown_text)
    layers = _extract_layers(normalized)
    return {
        "title": _infer_title(normalized),
        "diagram_type": _infer_diagram_type(normalized, _infer_title(normalized)),
        "layers": [
            {
                "name": layer.name,
                "description": layer.description,
                "layer_type": layer.layer_type,
                "sections": [
                    {
                        "title": section.title,
                        "body": section.description,
                        "rule_items": section.items,
                    }
                    for section in layer.sections
                ],
            }
            for layer in layers
        ],
    }


def detect_architecture_extraction_gaps(markdown_text: str, architecture: dict[str, Any]) -> list[dict[str, Any]]:
    normalized_markdown = _normalize_markdown(markdown_text)
    source_map = extract_architecture_source_map(markdown_text)
    actual_layers = {layer.get("name", ""): layer for layer in architecture.get("layers", [])}
    gaps: list[SectionExtractionGap] = []

    for source_layer in source_map.get("layers", []):
        layer_name = source_layer["name"]
        actual_layer = actual_layers.get(layer_name)
        if actual_layer is None:
            if layer_name not in KNOWN_LAYER_NAMES and layer_name in normalized_markdown:
                continue
            for section in source_layer.get("sections", []):
                gaps.append(
                    SectionExtractionGap(
                        layer_name=layer_name,
                        section_title=section["title"],
                        section_body=section["body"],
                        current_items=[],
                        reasons=["missing_layer"],
                    )
                )
            continue

        actual_sections = {section.get("title", ""): section for section in actual_layer.get("sections", [])}
        for source_section in source_layer.get("sections", []):
            section_title = source_section["title"]
            rule_items = source_section.get("rule_items", [])
            actual_section = actual_sections.get(section_title)
            if actual_section is None:
                if (
                    section_title == layer_name
                    and actual_layer.get("sections")
                    and _layer_sections_cover_source(actual_layer.get("sections", []), source_section["body"])
                ):
                    continue
                if layer_name not in KNOWN_LAYER_NAMES:
                    layer_items = [item for section in actual_layer.get("sections", []) for item in section.get("items", [])]
                    grounded_items = [item for item in layer_items if _item_is_grounded(item, source_section["body"])]
                    if len(grounded_items) >= max(1, len(layer_items) // 3):
                        continue
                gaps.append(
                    SectionExtractionGap(
                        layer_name=layer_name,
                        section_title=section_title,
                        section_body=source_section["body"],
                        current_items=[],
                        reasons=["missing_section"],
                    )
                )
                continue

            current_items = actual_section.get("items", [])
            reasons: list[str] = []
            if not current_items:
                reasons.append("missing_items")
            if any(item in PROPERTY_LIKE_ITEMS for item in current_items):
                reasons.append("property_like_items")
            if any(any(re.search(pattern, item) for pattern in NOISE_ITEM_PATTERNS) for item in current_items):
                reasons.append("noisy_items")
            overlap_count = sum(1 for item in current_items if item in rule_items)
            if rule_items and overlap_count < max(1, len(rule_items) // 2):
                reasons.append("low_rule_overlap")
            if len(current_items) < max(1, len(rule_items) // 2):
                reasons.append("under_extracted")
            if reasons:
                gaps.append(
                    SectionExtractionGap(
                        layer_name=layer_name,
                        section_title=section_title,
                        section_body=source_section["body"],
                        current_items=current_items,
                        reasons=sorted(set(reasons)),
                    )
                )

    return [gap.to_dict() for gap in gaps]


def _layer_sections_cover_source(sections: list[dict[str, Any]], source_text: str) -> bool:
    if not sections:
        return False
    covered_sections = 0
    for section in sections:
        title = section.get("title", "")
        items = section.get("items", [])
        if _item_is_grounded(title, source_text) or any(_item_is_grounded(item, source_text) for item in items):
            covered_sections += 1
    return covered_sections >= max(1, min(2, len(sections)))


def validate_architecture_json(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["architecture_json_must_be_object"]
    if not data.get("title"):
        errors.append("missing_title")
    if not data.get("diagram_type"):
        errors.append("missing_diagram_type")
    layers = data.get("layers")
    if not isinstance(layers, list) or not layers:
        errors.append("missing_layers")
        return errors
    layer_names: list[str] = []
    for layer_index, layer in enumerate(layers):
        if not isinstance(layer, dict):
            errors.append(f"layer_{layer_index}_must_be_object")
            continue
        layer_name = str(layer.get("name", "")).strip()
        if not layer_name:
            errors.append(f"layer_{layer_index}_missing_name")
        else:
            layer_names.append(layer_name)
        sections = layer.get("sections")
        if not isinstance(sections, list) or not sections:
            errors.append(f"layer_{layer_index}_missing_sections")
            continue
        for section_index, section in enumerate(sections):
            if not isinstance(section, dict):
                errors.append(f"layer_{layer_index}_section_{section_index}_must_be_object")
                continue
            if not str(section.get("title", "")).strip():
                errors.append(f"layer_{layer_index}_section_{section_index}_missing_title")
            items = section.get("items")
            if not isinstance(items, list) or not items:
                if section.get("section_type") == "container":
                    continue
                errors.append(f"layer_{layer_index}_section_{section_index}_missing_items")
                continue
            for item_index, item in enumerate(items):
                if not str(item).strip():
                    errors.append(f"layer_{layer_index}_section_{section_index}_item_{item_index}_empty")
    if len(layer_names) != len(set(layer_names)):
        errors.append("duplicate_layer_names")
    return errors


def validate_architecture_output_keys(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    allowed_top_keys = {
        "title",
        "diagram_type",
        "orientation",
        "layout",
        "layers",
        "connections",
        "design_principles",
    }
    allowed_layout_keys = {"layer_order", "show_right_banner", "right_banner_text", "side_labels", "cross_layer_labels"}
    allowed_layer_keys = {"name", "description", "layer_type", "sections"}
    allowed_section_keys = {"title", "description", "section_type", "items"}

    top_extra = sorted(set(data.keys()) - allowed_top_keys)
    if top_extra:
        errors.append(f"top_level_extra_keys:{'|'.join(top_extra)}")

    layout = data.get("layout", {})
    if isinstance(layout, dict):
        layout_extra = sorted(set(layout.keys()) - allowed_layout_keys)
        if layout_extra:
            errors.append(f"layout_extra_keys:{'|'.join(layout_extra)}")

    for layer_index, layer in enumerate(data.get("layers", [])):
        if not isinstance(layer, dict):
            continue
        layer_extra = sorted(set(layer.keys()) - allowed_layer_keys)
        if layer_extra:
            errors.append(f"layer_{layer_index}_extra_keys:{'|'.join(layer_extra)}")
        for section_index, section in enumerate(layer.get("sections", [])):
            if not isinstance(section, dict):
                continue
            section_extra = sorted(set(section.keys()) - allowed_section_keys)
            if section_extra:
                errors.append(f"layer_{layer_index}_section_{section_index}_extra_keys:{'|'.join(section_extra)}")
    return errors


def validate_architecture_semantics(data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    layers = data.get("layers", [])
    if len(layers) > MAX_RECOMMENDED_LAYER_COUNT:
        errors.append(f"too_many_layers_for_readable_rendering:{len(layers)}")
    for layer_index, layer in enumerate(data.get("layers", [])):
        layer_name = layer.get("name", "")
        if layer_name == "网络互联层":
            section_titles = {section.get("title", "") for section in layer.get("sections", [])}
            all_items = [item for section in layer.get("sections", []) for item in section.get("items", [])]
            if any("接口" in item for item in all_items) and "外部接口" not in section_titles:
                errors.append(f"layer_{layer_index}_missing_external_interface_section")
        for section_index, section in enumerate(layer.get("sections", [])):
            title = section.get("title", "")
            if _normalize_label_for_duplicate_check(title) == _normalize_label_for_duplicate_check(layer_name):
                errors.append(f"layer_{layer_index}_section_{section_index}_duplicates_layer_label:{title}")
            if not _is_valid_section_title(title):
                errors.append(f"layer_{layer_index}_section_{section_index}_weak_title:{title}")
            for item_index, item in enumerate(section.get("items", [])):
                if _normalize_label_for_duplicate_check(item) == _normalize_label_for_duplicate_check(title):
                    errors.append(f"layer_{layer_index}_section_{section_index}_item_{item_index}_duplicates_section_label:{item}")
                if item in PROPERTY_LIKE_ITEMS:
                    errors.append(f"layer_{layer_index}_section_{section_index}_item_{item_index}_property_like:{item}")
                if any(re.search(pattern, item) for pattern in NOISE_ITEM_PATTERNS):
                    errors.append(f"layer_{layer_index}_section_{section_index}_item_{item_index}_noise:{item}")
                if item in {"山地", "下雨", "城市", "村镇三类环境特征库"}:
                    errors.append(f"layer_{layer_index}_section_{section_index}_item_{item_index}_under_normalized:{item}")
                if len(item) == 1:
                    errors.append(f"layer_{layer_index}_section_{section_index}_item_{item_index}_too_short:{item}")
                if " " in item and re.search(r"[\u4e00-\u9fff] [\u4e00-\u9fff]", item):
                    errors.append(f"layer_{layer_index}_section_{section_index}_item_{item_index}_broken_spacing:{item}")
    return errors


def validate_architecture_against_markdown(data: dict[str, Any], markdown_text: str) -> list[str]:
    normalized = _normalize_markdown(markdown_text)
    expected_layers = _extract_layers(normalized)
    actual_layers = data.get("layers", [])
    errors: list[str] = []

    if not expected_layers:
        ungrounded: list[str] = []
        total_items = 0
        for layer_index, layer in enumerate(actual_layers):
            for section_index, section in enumerate(layer.get("sections", [])):
                for item_index, item in enumerate(section.get("items", [])):
                    total_items += 1
                    if not _item_is_grounded(str(item), normalized):
                        ungrounded.append(
                            f"layer_{layer_index}_section_{section_index}_item_{item_index}_ungrounded:{item}"
                        )
        grounded_items = total_items - len(ungrounded)
        min_grounded = max(1, int(total_items * 0.6)) if total_items else 0
        if grounded_items < min_grounded:
            errors.extend(ungrounded)
        return errors

    actual_layer_names_are_grounded = all(layer.get("name", "") and layer.get("name", "") in normalized for layer in actual_layers)
    if len(expected_layers) != len(actual_layers) and not actual_layer_names_are_grounded:
        errors.append(f"layer_count_mismatch:expected_{len(expected_layers)}_actual_{len(actual_layers)}")

    actual_by_name = {layer.get("name", ""): layer for layer in actual_layers}
    actual_names = [layer.get("name", "") for layer in actual_layers]
    expected_names = [layer.name for layer in expected_layers]
    if actual_names != expected_names and not actual_layer_names_are_grounded:
        errors.append(f"layer_order_mismatch:expected_{'|'.join(expected_names)}:actual_{'|'.join(actual_names)}")

    for layer_index, expected_layer in enumerate(expected_layers):
        actual_layer = actual_by_name.get(expected_layer.name)
        if actual_layer is None:
            errors.append(f"layer_{layer_index}_missing:{expected_layer.name}")
            continue
        actual_name = actual_layer.get("name", "")
        if actual_name != expected_layer.name:
            errors.append(f"layer_{layer_index}_name_mismatch:expected_{expected_layer.name}:actual_{actual_name}")

        expected_titles = [section.title for section in expected_layer.sections]
        actual_titles = [section.get("title", "") for section in actual_layer.get("sections", [])]
        self_titled_aggregate = len(expected_layer.sections) == 1 and expected_layer.sections[0].title == expected_layer.name
        actual_sections_are_grounded = any(
            _section_items_grounded(section, expected_layer.sections[0].description if self_titled_aggregate else expected_layer.description)
            for section in actual_layer.get("sections", [])
        )
        strict_sections = expected_layer.name in KNOWN_LAYER_NAMES and not (self_titled_aggregate and actual_sections_are_grounded)
        if strict_sections and expected_titles != actual_titles:
            missing_titles = [title for title in expected_titles if title not in actual_titles]
            extra_titles = [title for title in actual_titles if title not in expected_titles]
            if missing_titles:
                errors.append(f"layer_{layer_index}_missing_sections:{'|'.join(missing_titles)}")
            if extra_titles:
                errors.append(f"layer_{layer_index}_extra_sections:{'|'.join(extra_titles)}")

        expected_section_map = {section.title: section for section in expected_layer.sections}
        for section_index, actual_section in enumerate(actual_layer.get("sections", [])):
            title = actual_section.get("title", "")
            expected_section = expected_section_map.get(title)
            if not expected_section:
                if not strict_sections and _section_items_grounded(actual_section, expected_layer.description):
                    continue
                continue
            expected_items = _canonical_section_items(expected_section.title, expected_section.items)
            actual_items = _canonical_section_items(title, actual_section.get("items", []))
            unexpected_items = [item for item in actual_items if item not in expected_items]
            missing_items = [item for item in expected_items if item not in actual_items]
            if expected_items and len(actual_items) < max(1, len(expected_items) // 2):
                errors.append(
                    f"layer_{layer_index}_section_{section_index}_under_extracted:"
                    f"expected_{len(expected_items)}_actual_{len(actual_items)}:{title}"
                )
            if unexpected_items:
                errors.append(
                    f"layer_{layer_index}_section_{section_index}_unexpected_items:"
                    f"{title}:{'|'.join(unexpected_items[:6])}"
                )
            if missing_items and (len(expected_items) <= 6 or len(missing_items) >= max(2, len(expected_items) // 3)):
                errors.append(
                    f"layer_{layer_index}_section_{section_index}_missing_items:"
                    f"{title}:{'|'.join(missing_items[:6])}"
                )
    return errors


def repair_architecture_json(data: dict[str, Any]) -> dict[str, Any]:
    normalized = normalize_architecture_json(data)
    repaired_layers: list[dict[str, Any]] = []
    for layer in normalized.get("layers", []):
        repaired_sections: list[dict[str, Any]] = []
        for section in layer.get("sections", []):
            title = _repair_title(section.get("title", ""))
            items: list[str] = []
            for item in section.get("items", []):
                items.extend(_split_compound_item(_repair_item(item)))
            items = _repair_section_items(title, items)
            items = [item for item in items if _keep_item(item, layer.get("name", ""), title)]
            items = _dedupe_preserve_order(items)
            if not items:
                continue
            repaired_sections.append(
                {
                    "title": title,
                    "description": _normalize_text(section.get("description", "")),
                    "section_type": section.get("section_type", "module") or "module",
                    "items": items,
                }
            )
        if normalized.get("diagram_type") == "功能架构图":
            repaired_sections = _promote_generic_function_sections(layer.get("name", ""), repaired_sections)
        if repaired_sections:
            repaired_layers.append(
                {
                    "name": layer.get("name", ""),
                    "description": _normalize_text(layer.get("description", "")),
                    "layer_type": layer.get("layer_type", "generic"),
                    "sections": repaired_sections,
                }
            )
    normalized["layers"] = repaired_layers
    normalized["layout"]["layer_order"] = [layer["name"] for layer in repaired_layers]
    return normalized


def _promote_generic_function_sections(layer_name: str, sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if len(sections) != 1:
        return sections
    section = sections[0]
    title = section.get("title", "")
    items = section.get("items", [])
    if len(items) < 3:
        return sections
    generic_title = any(keyword in title for keyword in ["功能域", "功能模块", "功能体系"])
    mirrors_layer = layer_name and _normalize_label_for_duplicate_check(layer_name) in _normalize_label_for_duplicate_check(title)
    if not (generic_title or mirrors_layer):
        return sections
    return [
        {
            "title": item,
            "description": section.get("description", ""),
            "section_type": "container",
            "items": [],
        }
        for item in items
    ]


def align_architecture_to_markdown_skeleton(data: dict[str, Any], markdown_text: str) -> dict[str, Any]:
    normalized = normalize_architecture_json(data)
    expected_layers = _extract_layers(_normalize_markdown(markdown_text))
    actual_layers = normalized.get("layers", [])
    actual_by_name = {layer.get("name", ""): layer for layer in actual_layers}
    reordered_layers: list[dict[str, Any]] = []
    used_names: set[str] = set()

    for expected_layer in expected_layers:
        matched = actual_by_name.get(expected_layer.name)
        if matched is not None:
            reordered_layers.append(matched)
            used_names.add(expected_layer.name)
        else:
            # Use only the input markdown skeleton as a deterministic fallback
            # when the model omits a whole layer. This keeps the pipeline
            # grounded in the source document rather than in any ground truth.
            reordered_layers.append(expected_layer.to_dict())
            used_names.add(expected_layer.name)

    for actual_layer in actual_layers:
        actual_name = actual_layer.get("name", "")
        if actual_name not in used_names:
            reordered_layers.append(actual_layer)

    if reordered_layers:
        normalized["layers"] = reordered_layers
        actual_layers = reordered_layers

    for layer_index, expected_layer in enumerate(expected_layers):
        if layer_index >= len(actual_layers):
            break
        actual_layer = actual_layers[layer_index]
        if actual_layer.get("name", "") != expected_layer.name and expected_layer.name not in actual_by_name:
            actual_layer["name"] = expected_layer.name
        expected_sections = expected_layer.sections
        actual_sections = actual_layer.get("sections", [])
        if len(expected_sections) == len(actual_sections):
            for section_index, expected_section in enumerate(expected_sections):
                actual_section = actual_sections[section_index]
                expected_title_duplicates_layer = (
                    _normalize_label_for_duplicate_check(expected_section.title)
                    == _normalize_label_for_duplicate_check(expected_layer.name)
                )
                if not expected_title_duplicates_layer and (
                    not _is_valid_section_title(actual_section.get("title", "")) or expected_section.title
                ):
                    actual_section["title"] = expected_section.title
                expected_items = _canonical_section_items(expected_section.title, expected_section.items)
                actual_items = _canonical_section_items(expected_section.title, actual_section.get("items", []))
                if expected_items:
                    actual_in_expected = [item for item in actual_items if item in expected_items]
                    unexpected_items = [item for item in actual_items if item not in expected_items]
                    missing_items = [item for item in expected_items if item not in actual_in_expected]
                    if unexpected_items or len(actual_in_expected) < max(1, len(expected_items) // 2):
                        actual_section["items"] = expected_items[:]
                    elif missing_items and (len(expected_items) <= 6 or len(missing_items) >= max(2, len(expected_items) // 3)):
                        actual_section["items"] = expected_items[:]
        elif len(actual_sections) == 1 and len(expected_sections) > 1:
            actual_title = actual_sections[0].get("title", "")
            if not _is_valid_section_title(actual_title) or actual_title in {"通信与服务", "网络通信与接口", "基础资源"}:
                actual_layer["sections"] = [section.to_dict() for section in expected_sections]
    normalized["layout"]["layer_order"] = [layer.get("name", "") for layer in normalized.get("layers", [])]
    return normalized


def architecture_json_schema() -> dict[str, Any]:
    return {
        "title": "架构图标题",
        "diagram_type": "总体架构图 | 技术架构图 | 部署架构图 | 数据架构图 | 功能架构图",
        "orientation": "vertical_layers",
        "layout": {
            "layer_order": ["layer_name_1", "layer_name_2", "layer_name_3"],
            "show_right_banner": False,
            "right_banner_text": "",
            "side_labels": [],
            "cross_layer_labels": [],
        },
        "layers": [
            {
                "name": "层名称",
                "description": "该层简述",
                "layer_type": "base | resource | network | service | ability | generic",
                "sections": [
                    {
                        "title": "分组标题",
                        "description": "分组简述",
                        "section_type": "module | cards",
                        "items": ["能力项1", "能力项2", "能力项3"],
                    }
                ],
            }
        ],
        "connections": [
            {
                "id": "c1",
                "source": {"level": "item", "layer": "源层", "section": "源分组", "item": "源模块"},
                "target": {"level": "item", "layer": "目标层", "section": "目标分组", "item": "目标模块"},
                "relation_type": "调用 | 依赖 | 支撑 | 包含 | 部署 | 连接 | 集成",
                "label": "连线短备注",
                "note": "可选说明",
            }
        ],
    }


def extract_architecture_skeleton_from_markdown(markdown_text: str) -> dict[str, Any]:
    normalized = _normalize_markdown(markdown_text)
    layers = _extract_layers(normalized)
    return {
        "title": _infer_title(normalized),
        "diagram_type": _infer_diagram_type(normalized, _infer_title(normalized)),
        "layers": [
            {
                "name": layer.name,
                "sections": [
                    {
                        "title": section.title,
                        "reference_items": section.items[: min(4, len(section.items))],
                        "reference_item_count": len(section.items),
                    }
                    for section in layer.sections
                ],
            }
            for layer in layers
        ],
    }


def build_architecture_extraction_prompt(
    markdown_text: str,
    diagram_type_hint: str = "技术架构图",
    template_context: dict[str, Any] | None = None,
) -> str:
    schema = json.dumps(architecture_json_schema(), ensure_ascii=False, indent=2)
    skeleton = json.dumps(extract_architecture_skeleton_from_markdown(markdown_text), ensure_ascii=False, indent=2)
    template_text = ""
    if template_context:
        template_text = (
            "下面是从参考架构图人工校准出的模板标签。"
            "模板只约束“层/系统/域、分组、块”的标签边界和顺序；"
            "技术描述用于补充说明，不得覆盖模板中的图上标签。"
            "如果模板与文档中的说明性标题冲突，优先采用模板标签。\n"
            "模板模式硬约束：top_labels、side_labels、cross_layer_labels、hierarchy.sections、items 是允许输出的完整标签集合；"
            "不得新增模板外的顶层标签、分组标签或叶子块标签。"
            "side_labels 和 cross_layer_labels 必须放在 layout 中，不要塞进某个 layer。\n"
            f"{json.dumps(template_context, ensure_ascii=False, indent=2)}\n\n"
        )
    return (
        "你是一个架构图结构抽取器。"
        "请从输入文档中抽取固定 JSON，不要输出解释，不要输出 markdown，只输出 JSON。\n\n"
        f"图类型提示：{diagram_type_hint}\n\n"
        f"{template_text}"
        "下面是规则预解析出来的骨架。"
        "如果没有参考模板，layer 名称和 section 标题优先以这个骨架为准；"
        "如果有参考模板，骨架只作为原文线索，不得替代模板标签。"
        "不要改写明确标题，不要合并并列 section。\n"
        f"{skeleton}\n\n"
        "要求：\n"
        "1. 最外层字段只能包含 title, diagram_type, orientation, layout, layers, connections；layout 可包含 layer_order, show_right_banner, right_banner_text, side_labels, cross_layer_labels。\n"
        "2. orientation 固定为 vertical_layers。\n"
        "3. layers 必须按图或文档中的顶层顺序输出；不要假设固定 5 层，通常 1-15 个顶层类别都应支持；功能图可把“系统”映射为 layer，数据图可把“数据域”映射为 layer。\n"
        "4. 每个 layer 必须有 sections，每个非容器 section 必须有 items；容器 section 可用 section_type=container 且 items=[]。\n"
        "5. section 标题不能留空；如果图或原文有明确标题，保留原标签，不要随意改写成更泛的名字。\n"
        "6. 每个 section 最终只能输出 title, description, section_type, items 这四类字段；禁止输出 "
        "reference_items, reference_item_count, sample_items, item_count 这类参考字段。\n"
        "7. items 只保留模块、能力、服务、资源名称，不要写长句解释。\n"
        "7a. connections 只抽取原文或“绘制要求”中明确要求展示的静态架构关系；没有明确静态关系则 connections=[]。每条连接必须有 source、target、relation_type；只允许 layer->layer、section->section 或 item->item，不允许 layer/section/item 混连；label/note 不得生造。\n"
        "7b. 架构图不是流程图：禁止把业务步骤、先后顺序、开始/结束、判断分支、控制流、数据流、消息流、事件流、反馈、回流、闭环、循环等过程语义写入 connections。包含“流程/反馈”等字样的模块名可作为 item 保留，但不能因此生成流程连线。\n"
        "8. 不要把多个 section 合并成一个 section；不同标题、不同系统、不同数据域必须分开。\n"
        "9. 不要把长枚举概括成少数大类；优先保留原文中的块级条目。\n"
        "10. 如果原文出现并列 section，例如“A：… B：… C：…”，必须拆成多个 section。\n"
        "11. 如果骨架里某个 section 给了 reference_item_count，输出 item 数量不要明显少于原文，不能只保留 1-2 个大类。\n"
        "12. 不要虚构文档里不存在、且参考模板里也不存在的模块。\n"
        "13. 参考模板存在时，顶层标签、section 标签、items 标签必须与模板完全一致；不要新增模板外标签，不要用说明性段落标题替换图上标签。\n"
        "14. 参考模板中的 side_labels、cross_layer_labels 必须原样写入 layout.side_labels 和 layout.cross_layer_labels。\n\n"
        "常见错误，必须避免：\n"
        "- 空 section 标题\n"
        "- 把图上多个相邻分组压缩成一个泛化分组\n"
        "- 把系统名、数据域名、层名互相替换\n"
        "- 把说明句、设计原则、调用关系写成图上块标签\n"
        "- 把长枚举概括成过粗的大类\n"
        "- 把说明句写进 items\n\n"
        "目标 JSON 结构示例：\n"
        f"{schema}\n\n"
        "输入文档：\n"
        f"{markdown_text}\n"
    )


def build_qwen_extraction_prompt(
    markdown_text: str,
    diagram_type_hint: str = "技术架构图",
    template_context: dict[str, Any] | None = None,
) -> str:
    return build_architecture_extraction_prompt(markdown_text, diagram_type_hint, template_context=template_context)


def build_architecture_json_repair_prompt(
    markdown_text: str,
    current_json: dict[str, Any],
    validation_errors: dict[str, list[Any]],
    diagram_type_hint: str = "技术架构图",
) -> str:
    schema = json.dumps(architecture_json_schema(), ensure_ascii=False, indent=2)
    current = json.dumps(current_json, ensure_ascii=False, indent=2)
    errors = json.dumps(validation_errors, ensure_ascii=False, indent=2)
    return (
        "你是一个架构图 JSON 修复器。"
        "只修复给定 JSON，不要重新自由生成，不要输出解释，不要输出 markdown，只输出 JSON。\n\n"
        f"图类型提示：{diagram_type_hint}\n\n"
        "必须遵守：\n"
        "1. 保持 title, diagram_type, orientation, layout, layers, connections 顶层 schema。\n"
        "2. 只能使用输入文档中出现的标签或当前 JSON 中已有且能被输入文档支持的标签，不要引入 ground truth 或图片里的额外内容。\n"
        "3. 修复层级坍缩：section.title 不能等于所属 layer.name；item 不能等于所属 section.title。\n"
        "4. 如果某个 layer 只有一个同名 section，应根据该 section 的 items 拆分：\n"
        "   - 对功能/数据/技术/部署类描述，如果 items 是并列模块/组件/数据对象，可把这些 items 提升为多个 section；\n"
        "   - 如果原文只给出了并列条目、没有更细功能点，则每个新 section 的 items 可以放与该 section 相关的更细短语；没有更细短语时放空的 container section 不可用于最终输出，改用一个中性 section 名如“功能模块”“技术组件”“数据对象”。\n"
        "5. 如果 section 只有一个 item 且 item 等于 section.title，说明小类和条目重复；删除重复 item，并从原文该段中抽取真正的下级条目。\n"
        "6. items 只保留短标签，不要保留说明句。\n"
        "7. 不要改动已经合理的层顺序和 section 顺序。\n"
        "8. 架构图不是流程图：connections 只能保留静态架构关系；必须删除业务步骤、先后顺序、开始/结束、判断分支、控制流、数据流、消息流、事件流、反馈、回流、闭环、循环等过程关系。模块名中出现“流程/反馈”可以保留为 item，但不能生成流程连线。\n\n"
        "当前 validation errors：\n"
        f"{errors}\n\n"
        "目标 JSON schema：\n"
        f"{schema}\n\n"
        "当前 JSON：\n"
        f"{current}\n\n"
        "输入文档：\n"
        f"{markdown_text}\n"
    )


def build_json_retry_prompt(
    previous_prompt: str,
    previous_output: str,
    parse_error: str,
) -> str:
    return (
        "你上一次输出不是合法 JSON。请重新输出，必须严格满足：\n"
        "1. 只输出一个 JSON object。\n"
        "2. 不要 markdown，不要代码围栏，不要解释。\n"
        "3. 输出必须以 { 开头，以 } 结尾。\n"
        "4. 字段和结构仍然遵守原任务要求。\n\n"
        f"解析错误：{parse_error}\n\n"
        "上一次输出：\n"
        f"{previous_output[:4000]}\n\n"
        "原任务：\n"
        f"{previous_prompt}\n"
    )


def build_llm_section_patch_prompt(
    markdown_text: str,
    layer_name: str,
    section_title: str,
    section_body: str,
    current_items: list[str] | None = None,
) -> str:
    current_items = current_items or []
    return (
        "你是一个架构文档补全器。"
        "不要重做整篇文档抽取，只修复一个 section 的 items。"
        "只输出 JSON，不要解释。\n\n"
        "输出格式：\n"
        '{\n'
        '  "layer_name": "层名",\n'
        '  "section_title": "section标题",\n'
        '  "items": ["条目1", "条目2"]\n'
        '}\n\n'
        "约束：\n"
        "1. layer_name 和 section_title 必须与输入一致。\n"
        "2. 只补 items，不要改 layer，不要改 section 标题。\n"
        "3. items 必须来自 section 原文，不要概括成更粗的大类。\n"
        "4. items 必须是可画成块/卡片的短名称，不要写解释句。\n"
        "5. 不要输出原文里没有的模块。\n\n"
        f"整篇文档标题：{_infer_title(_normalize_markdown(markdown_text))}\n"
        f"层名：{layer_name}\n"
        f"Section 标题：{section_title}\n"
        f"当前规则抽取 items：{json.dumps(current_items, ensure_ascii=False)}\n"
        f"Section 原文：{section_body}\n"
    )


def apply_llm_section_patch(
    architecture: dict[str, Any],
    markdown_text: str,
    llm_patch: dict[str, Any],
) -> dict[str, Any]:
    normalized = normalize_architecture_json(architecture)
    layer_name = _normalize_text(llm_patch.get("layer_name", ""))
    section_title = _normalize_text(llm_patch.get("section_title", ""))
    patch_items = [_normalize_item_text(item) for item in llm_patch.get("items", []) if _normalize_item_text(item)]
    if not layer_name or not section_title or not patch_items:
        return normalized

    source_map = extract_architecture_source_map(markdown_text)
    source_layer = next((layer for layer in source_map["layers"] if layer["name"] == layer_name), None)
    if source_layer is None:
        return normalized
    source_section = next((section for section in source_layer["sections"] if section["title"] == section_title), None)
    if source_section is None:
        return normalized

    allowed_items = set(source_section.get("rule_items", []))
    filtered_items = [item for item in patch_items if item in allowed_items]
    if not filtered_items:
        return normalized

    for layer in normalized.get("layers", []):
        if layer.get("name") != layer_name:
            continue
        for section in layer.get("sections", []):
            if section.get("title") == section_title:
                section["items"] = _dedupe_preserve_order(filtered_items)
                return normalized
    return normalized


def parse_json_from_model_output(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    if not text:
        raise ValueError("empty_model_output")
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
        text = text.strip()
    try:
        parsed = json.loads(text)
        if not isinstance(parsed, dict):
            raise ValueError("model_output_is_not_json_object")
        return parsed
    except json.JSONDecodeError:
        pass

    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        candidate = text[start:end + 1]
        parsed = json.loads(candidate)
        if not isinstance(parsed, dict):
            raise ValueError("model_output_is_not_json_object")
        return parsed
    raise ValueError("no_json_object_found_in_model_output")


def subset_architecture_by_diagram_type(architecture: dict[str, Any], diagram_type: str) -> dict[str, Any]:
    selected_layers = _filter_layers_for_diagram_type(architecture.get("layers", []), diagram_type)
    subset = {
        "title": diagram_type,
        "diagram_type": diagram_type,
        "orientation": architecture.get("orientation", "vertical_layers"),
        "layout": {
            "layer_order": [layer["name"] for layer in selected_layers],
            "show_right_banner": False,
            "right_banner_text": "",
            "side_labels": [],
            "cross_layer_labels": [],
        },
        "layers": selected_layers,
    }
    return repair_architecture_json(subset)


def architecture_json_to_markdown(architecture: dict[str, Any]) -> str:
    lines = [f"{architecture.get('title', '架构图')}。"]
    for index, layer in enumerate(architecture.get("layers", []), start=1):
        lines.append(f"（{index}）{layer['name']}")
        description = _clean_layer_description_for_markdown(layer.get("description", ""))
        if description:
            lines.append(description)
        for section in layer.get("sections", []):
            items = "、".join(section.get("items", []))
            lines.append(f"{section['title']}：包含{items}。")
    return "\n".join(lines) + "\n"


def generate_drawio_xml_from_architecture_json(architecture: dict[str, Any]) -> str:
    architecture = _apply_render_profile(architecture)
    diagram_type = architecture.get("diagram_type", "")
    if diagram_type in {"树型组成结构图", "系统/模块/功能组成结构图"}:
        return _generate_tree_composition_drawio_xml(architecture)
    if diagram_type == "技术架构图":
        return _generate_technical_drawio_xml(architecture)
    if diagram_type == "部署架构图":
        return _generate_banded_drawio_xml(architecture, diagram_type="部署架构图")

    # Architecture-style diagrams share the same hierarchical layout contract:
    # top-level categories stack vertically, while their sections and cards are
    # packed inside each band. Diagram type should affect styling, not force a
    # different geometry unless the type is genuinely non-hierarchical.
    layout = architecture.get("layout", {})
    show_right_banner = layout.get("show_right_banner", False)
    side_labels = [str(label) for label in layout.get("side_labels", []) if str(label).strip()]
    cross_layer_labels = [str(label) for label in layout.get("cross_layer_labels", []) if str(label).strip()]
    show_right_column = show_right_banner or bool(side_labels)
    left_margin = 16
    top_margin = 20
    layer_label_width = 30
    content_x = left_margin + 46
    content_width = _content_width_for_diagram_type(diagram_type, show_right_column)
    layer_bg_width = content_width + 44
    right_banner_gap = 15
    right_banner_width = 45 if show_right_banner else 88
    page_width = left_margin + layer_bg_width + (right_banner_gap + right_banner_width + 30 if show_right_column else 40)

    root = ET.Element("mxfile", host="app.diagrams.net", version="24.7.17", type="device")
    diagram = ET.SubElement(root, "diagram", id="generated-architecture", name="Page-1")
    graph_model = ET.SubElement(
        diagram,
        "mxGraphModel",
        dx="1434",
        dy="830",
        grid="1",
        gridSize="10",
        guides="1",
        tooltips="1",
        connect="1",
        arrows="1",
        fold="1",
        page="1",
        pageScale="1",
        pageWidth=str(page_width),
        pageHeight="2200",
        math="0",
        shadow="0",
    )
    root_elem = ET.SubElement(graph_model, "root")
    ET.SubElement(root_elem, "mxCell", id="0")
    ET.SubElement(root_elem, "mxCell", id="1", parent="0")

    cell_counter = 2
    current_y = top_margin
    layers = architecture.get("layers", [])
    layer_styles = _styles_for_layers(layers, diagram_type)

    if show_right_banner:
        right_text = layout.get("right_banner_text", "")
        right_banner_x = left_margin + layer_bg_width + right_banner_gap
        _append_cell(
            root_elem,
            "right_vertical_theme",
            right_text,
            "rounded=0;whiteSpace=wrap;html=1;fontStyle=1;align=center;verticalAlign=middle;rotation=270;fillColor=#dae8fc;strokeColor=#6c8ebf;strokeWidth=1;",
            right_banner_x,
            20,
            right_banner_width,
            1800,
        )

    for layer_index, layer in enumerate(layers):
        layer_name = layer["name"]
        style = layer_styles[layer_index]
        layer_height = _estimate_layer_height(layer, content_width)
        section_y = current_y + 15
        section_height = layer_height - 30

        _append_cell(
            root_elem,
            f"layer_bg_{cell_counter}",
            "",
            f"rounded=0;whiteSpace=wrap;html=1;fillColor=none;strokeWidth=2;strokeColor={style['border']};",
            left_margin,
            current_y,
            layer_bg_width,
            layer_height,
        )
        cell_counter += 1
        _append_cell(
            root_elem,
            f"layer_label_{cell_counter}",
            layer_name,
            f"rounded=0;whiteSpace=wrap;html=1;fontStyle=1;align=center;verticalAlign=middle;rotation=270;strokeWidth=1;fillColor={style['label_fill']};strokeColor={style['label_stroke']};",
            left_margin,
            current_y,
            layer_label_width,
            layer_height,
        )
        cell_counter += 1

        sections = layer.get("sections", [])
        layouts = _layout_sections(sections, content_x, section_y, content_width, section_height, layer_name)
        for section_index, (section, (x, y, width, height)) in enumerate(zip(sections, layouts)):
            cell_counter = _append_section_with_items(
                root_elem,
                cell_counter,
                section,
                x,
                y,
                width,
                height,
                _palette_from_style(style),
                diagram_type=diagram_type,
            )

        current_y += layer_height + 10

    if side_labels and not show_right_banner:
        right_x = left_margin + layer_bg_width + right_banner_gap
        total_height = max(120, current_y - top_margin - 10)
        gap = 8
        label_height = max(34, int((total_height - gap * (len(side_labels) - 1)) / len(side_labels)))
        side_y = top_margin
        for index, label in enumerate(side_labels):
            _append_cell(
                root_elem,
                f"side_label_{index}",
                label,
                "rounded=1;whiteSpace=wrap;html=1;fontStyle=1;align=center;verticalAlign=middle;fillColor=#f5f5f5;strokeColor=#666666;strokeWidth=1;",
                right_x,
                side_y,
                right_banner_width,
                label_height,
            )
            side_y += label_height + gap

    if cross_layer_labels:
        cross_y = current_y + 4
        for index, label in enumerate(cross_layer_labels):
            _append_cell(
                root_elem,
                f"cross_label_{index}",
                label,
                "rounded=1;whiteSpace=wrap;html=1;fontStyle=1;align=center;verticalAlign=middle;fillColor=#dae8fc;strokeColor=#6c8ebf;strokeWidth=1;",
                left_margin,
                cross_y,
                layer_bg_width,
                42,
            )
            cross_y += 50
        current_y = cross_y

    graph_model.set("pageHeight", str(current_y + 30))
    right_banner_geometry = root_elem.find("./mxCell[@id='right_vertical_theme']/mxGeometry")
    if right_banner_geometry is not None:
        right_banner_geometry.set("height", str(max(120, current_y - top_margin - 10)))

    return ET.tostring(root, encoding="unicode")


def validate_drawio_xml(xml_text: str) -> list[str]:
    errors: list[str] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        return [f"xml_parse_error:{exc}"]
    if root.tag != "mxfile":
        errors.append("missing_mxfile_root")
    diagram = root.find("diagram")
    if diagram is None:
        errors.append("missing_diagram")
        return errors
    graph_model = diagram.find("mxGraphModel")
    if graph_model is None:
        errors.append("missing_mxGraphModel")
        return errors
    graph_root = graph_model.find("root")
    if graph_root is None:
        errors.append("missing_root")
        return errors
    cells = graph_root.findall("mxCell")
    if len(cells) < 2:
        errors.append("too_few_cells")
    vertex_cells = [cell for cell in cells if cell.get("vertex") == "1"]
    if not vertex_cells:
        errors.append("missing_vertex_cells")
    return errors


def _new_drawio_document(page_width: int, page_height: int = 1800) -> tuple[ET.Element, ET.Element, ET.Element]:
    root = ET.Element("mxfile", host="app.diagrams.net", version="24.7.17", type="device")
    diagram = ET.SubElement(root, "diagram", id="generated-architecture", name="Page-1")
    graph_model = ET.SubElement(
        diagram,
        "mxGraphModel",
        dx="1434",
        dy="830",
        grid="1",
        gridSize="10",
        guides="1",
        tooltips="1",
        connect="1",
        arrows="1",
        fold="1",
        page="1",
        pageScale="1",
        pageWidth=str(page_width),
        pageHeight=str(page_height),
        math="0",
        shadow="0",
    )
    root_elem = ET.SubElement(graph_model, "root")
    ET.SubElement(root_elem, "mxCell", id="0")
    ET.SubElement(root_elem, "mxCell", id="1", parent="0")
    return root, graph_model, root_elem


def _generate_functional_drawio_xml(architecture: dict[str, Any]) -> str:
    layers = architecture.get("layers", [])
    page_width = 1800
    margin = 24
    row_gap = 14
    label_width = 70
    label_gap = 16
    content_x = margin + label_width + label_gap
    content_width = page_width - content_x - margin
    row_heights = [_estimate_functional_band_height(layer, content_width) for layer in layers]
    page_height = margin * 2 + sum(row_heights) + max(0, len(layers) - 1) * row_gap
    root, graph_model, root_elem = _new_drawio_document(page_width, page_height)
    cell_counter = 2
    layer_styles = _styles_for_layers(layers, "功能架构图")
    _append_cell(
        root_elem,
        f"functional_bg_{cell_counter}",
        "",
        "rounded=0;whiteSpace=wrap;html=1;fillColor=#ffffff;strokeColor=none;",
        0,
        0,
        page_width,
        page_height,
    )
    cell_counter += 1
    y = margin
    for layer_index, layer in enumerate(layers):
        row_height = row_heights[layer_index]
        style = layer_styles[layer_index]
        palette = _palette_from_style(style)
        _append_cell(
            root_elem,
            f"functional_side_{cell_counter}",
            layer.get("name", ""),
            (
                "rounded=0;whiteSpace=wrap;html=1;fontStyle=1;align=center;verticalAlign=middle;"
                f"rotation=270;fillColor={style['label_fill']};strokeColor={style['label_stroke']};strokeWidth=1;"
            ),
            margin,
            y,
            label_width,
            row_height,
        )
        cell_counter += 1
        _append_cell(
            root_elem,
            f"functional_system_box_{cell_counter}",
            "",
            f"rounded=0;whiteSpace=wrap;html=1;fillColor=#ffffff;strokeWidth=2;strokeColor={palette['border']};",
            content_x,
            y,
            content_width,
            row_height,
        )
        cell_counter += 1

        sections = layer.get("sections", [])
        if _all_container_sections(sections):
            layouts = _layout_container_sections(sections, content_x + 14, y + 20, content_width - 28, row_height - 40)
        else:
            layouts = _layout_sections(sections, content_x + 14, y + 16, content_width - 28, row_height - 32, layer.get("name", ""))
        for section, (sx, sy, sw, sh) in zip(sections, layouts):
            cell_counter = _append_section_with_items(
                root_elem,
                cell_counter,
                section,
                sx,
                sy,
                sw,
                sh,
                palette,
                diagram_type="功能架构图",
            )
        y += row_height + row_gap

    graph_model.set("pageHeight", str(page_height))
    return ET.tostring(root, encoding="unicode")


def _generate_tree_composition_drawio_xml(architecture: dict[str, Any]) -> str:
    items = _tree_composition_items(architecture)
    root_label = _tree_composition_root_label(architecture)
    count = max(1, len(items))
    page_width = max(520, 120 + count * 104)
    page_height = 430
    margin = 24
    root_x = margin
    root_y = 20
    root_width = page_width - margin * 2
    root_height = 44
    trunk_y = 112
    child_top = 132
    child_width = 42
    child_height = 258
    root_center_x = root_x + root_width // 2

    root, graph_model, root_elem = _new_drawio_document(page_width, page_height)
    cell_counter = 2
    box_style = "whiteSpace=wrap;html=1;fillColor=#f5f5f5;strokeColor=#000000;strokeWidth=1;fontSize=18;fontStyle=0;"
    line_style = "rounded=0;whiteSpace=wrap;html=1;fillColor=#000000;strokeColor=none;"
    child_style = (
        "whiteSpace=wrap;html=1;fillColor=#f5f5f5;strokeColor=#000000;strokeWidth=1;"
        "fontSize=18;fontStyle=0;align=center;verticalAlign=middle;rotation=270;"
    )
    _append_cell(
        root_elem,
        f"tree_root_{cell_counter}",
        root_label,
        box_style + "align=center;verticalAlign=middle;",
        root_x,
        root_y,
        root_width,
        root_height,
    )
    cell_counter += 1
    _append_cell(root_elem, f"tree_root_line_{cell_counter}", "", line_style, root_center_x - 1, root_y + root_height, 2, trunk_y - (root_y + root_height))
    cell_counter += 1

    available_width = root_width - 30
    if count == 1:
        centers = [root_center_x]
    else:
        step = available_width / (count - 1)
        centers = [int(root_x + 15 + index * step) for index in range(count)]
    first_center = centers[0]
    last_center = centers[-1]
    _append_cell(root_elem, f"tree_trunk_{cell_counter}", "", line_style, first_center, trunk_y, max(2, last_center - first_center), 2)
    cell_counter += 1

    for item, center_x in zip(items, centers):
        _append_cell(root_elem, f"tree_branch_{cell_counter}", "", line_style, center_x - 1, trunk_y, 2, child_top - trunk_y)
        cell_counter += 1
        _append_cell(
            root_elem,
            f"tree_child_{cell_counter}",
            item,
            child_style,
            center_x - child_width // 2,
            child_top,
            child_width,
            child_height,
        )
        cell_counter += 1

    graph_model.set("pageWidth", str(page_width))
    graph_model.set("pageHeight", str(page_height))
    return ET.tostring(root, encoding="unicode")


def _tree_composition_items(architecture: dict[str, Any]) -> list[str]:
    items: list[str] = []
    for layer in architecture.get("layers", []):
        for section in layer.get("sections", []):
            for item in section.get("items", []):
                text = _normalize_text(str(item))
                if text and text not in items:
                    items.append(text)
    return items


def _tree_composition_root_label(architecture: dict[str, Any]) -> str:
    title = _normalize_text(str(architecture.get("title", "")))
    if title and not title.startswith("图"):
        return title
    for layer in architecture.get("layers", []):
        description = _normalize_text(str(layer.get("description", "")))
        if "软件" in description:
            return "软件"
        name = _normalize_text(str(layer.get("name", "")))
        if name and name not in {"系统模块", "功能模块"}:
            return name
    return "系统"


def _generate_banded_drawio_xml(architecture: dict[str, Any], diagram_type: str) -> str:
    layout = architecture.get("layout", {})
    side_labels = [str(label) for label in layout.get("side_labels", []) if str(label).strip()]
    page_width = 1800
    margin = 30
    side_width = _technical_side_label_width(side_labels) if side_labels and diagram_type == "技术架构图" else (220 if side_labels else 0)
    side_gap = 20 if side_labels and diagram_type == "技术架构图" else (18 if side_labels else 0)
    content_width = page_width - margin * 2 - side_width - side_gap
    root, graph_model, root_elem = _new_drawio_document(page_width)
    cell_counter = 2
    layer_styles = _styles_for_layers(architecture.get("layers", []), diagram_type)
    y = margin
    for layer_index, layer in enumerate(architecture.get("layers", [])):
        style = layer_styles[layer_index]
        band_height = _estimate_layer_height(layer, content_width) + 8
        _append_cell(
            root_elem,
            f"band_box_{cell_counter}",
            "",
            f"rounded=0;whiteSpace=wrap;html=1;fillColor=none;strokeWidth=2;strokeColor={style['border']};",
            margin,
            y,
            content_width,
            band_height,
        )
        cell_counter += 1
        _append_cell(
            root_elem,
            f"band_header_{cell_counter}",
            layer.get("name", ""),
            f"rounded=0;whiteSpace=wrap;html=1;fontStyle=1;align=center;verticalAlign=middle;fillColor={style['label_fill']};strokeColor={style['label_stroke']};strokeWidth=1;",
            margin,
            y,
            content_width,
            34,
        )
        cell_counter += 1
        sections = layer.get("sections", [])
        layouts = _layout_sections(sections, margin + 12, y + 48, content_width - 24, band_height - 60, layer.get("name", ""))
        for section_index, (section, (sx, sy, sw, sh)) in enumerate(zip(sections, layouts)):
            cell_counter = _append_section_with_items(
                root_elem,
                cell_counter,
                section,
                sx,
                sy,
                sw,
                sh,
                _palette_from_style(style),
                diagram_type=diagram_type,
            )
        y += band_height + 14

    if side_labels:
        side_x = margin + content_width + side_gap
        side_y = margin + 50 if diagram_type == "技术架构图" else margin
        total_height = max(120, y - margin - 14)
        label_gap = 20 if diagram_type == "技术架构图" else 10
        if diagram_type == "技术架构图":
            label_heights = _technical_side_label_heights(side_labels, max(120, total_height - 50), label_gap)
        else:
            label_height = max(56, int((total_height - label_gap * (len(side_labels) - 1)) / len(side_labels)))
            label_heights = [label_height for _ in side_labels]
        for index, label in enumerate(side_labels):
            current_height = label_heights[index]
            side_style = (
                "rounded=1;whiteSpace=wrap;html=1;fontSize=18;align=center;verticalAlign=middle;"
                "rotation=90;arcSize=10;fillColor=#ffd6d6;strokeColor=#000000;strokeWidth=1;"
                if diagram_type == "技术架构图"
                else "rounded=0;whiteSpace=wrap;html=1;fontStyle=1;align=center;verticalAlign=middle;fillColor=#efefef;strokeColor=#7f7f7f;strokeWidth=1;"
            )
            _append_cell(
                root_elem,
                f"tech_side_{index}",
                label,
                side_style,
                side_x,
                side_y,
                side_width,
                current_height,
            )
            side_y += current_height + label_gap

    graph_model.set("pageHeight", str(y + margin))
    return ET.tostring(root, encoding="unicode")


def _generate_technical_drawio_xml(architecture: dict[str, Any]) -> str:
    layout = architecture.get("layout", {})
    side_labels = [str(label) for label in layout.get("side_labels", []) if str(label).strip()]
    page_width = 1800
    margin = 18
    layer_label_width = 70
    layer_gap = 12
    content_gap = 10
    side_gap = 30 if side_labels else 0
    side_width = _technical_side_label_width(side_labels) if side_labels else 0
    content_x = margin + layer_label_width + content_gap
    content_width = page_width - content_x - side_gap - side_width - margin

    root, graph_model, root_elem = _new_drawio_document(page_width)
    cell_counter = 2
    y = margin
    band_positions: list[tuple[int, int, dict[str, Any]]] = []
    layers = architecture.get("layers", [])
    layer_styles = _styles_for_layers(layers, "技术架构图")

    for layer_index, layer in enumerate(layers):
        style = layer_styles[layer_index]
        section_layout_width = max(100, content_width - 40)
        band_height = _estimate_compact_layer_height(layer, section_layout_width, min_height=112, vertical_padding=52)
        band_positions.append((y, band_height, layer))
        _append_cell(
            root_elem,
            f"tech_layer_label_{cell_counter}",
            layer.get("name", ""),
            (
                "rounded=0;whiteSpace=wrap;html=1;fontStyle=1;fontSize=18;align=center;verticalAlign=middle;"
                f"rotation=90;fillColor={style['label_fill']};strokeColor=#000000;strokeWidth=1;"
            ),
            margin,
            y,
            layer_label_width,
            band_height,
        )
        cell_counter += 1
        _append_cell(
            root_elem,
            f"tech_band_box_{cell_counter}",
            "",
            f"rounded=0;whiteSpace=wrap;html=1;fillColor=none;strokeWidth=2;strokeColor={style['border']};",
            content_x,
            y,
            content_width,
            band_height,
        )
        cell_counter += 1

        sections = layer.get("sections", [])
        layouts = _layout_sections(
            sections,
            content_x + 20,
            y + 24,
            content_width - 40,
            band_height - 44,
            layer.get("name", ""),
        )
        for section_index, (section, (sx, sy, sw, sh)) in enumerate(zip(sections, layouts)):
            cell_counter = _append_section_with_items(
                root_elem,
                cell_counter,
                section,
                sx,
                sy,
                sw,
                sh,
                _palette_from_style(style),
                diagram_type="技术架构图",
            )
        y += band_height + layer_gap

    if side_labels:
        side_x = content_x + content_width + side_gap
        for index, label in enumerate(side_labels):
            if index < len(band_positions):
                side_y, side_height, _ = band_positions[index]
            else:
                side_y = margin + index * 140
                side_height = 120
            side_height = max(92, side_height)
            _append_cell(
                root_elem,
                f"tech_side_{index}",
                label,
                (
                    "rounded=1;whiteSpace=wrap;html=1;fontSize=18;align=center;verticalAlign=middle;"
                    "rotation=90;arcSize=10;fillColor=#ffd6d6;strokeColor=#000000;strokeWidth=1;"
                ),
                side_x,
                side_y,
                side_width,
                side_height,
            )

    graph_model.set("pageHeight", str(y + margin))
    return ET.tostring(root, encoding="unicode")


def _generate_data_drawio_xml(architecture: dict[str, Any]) -> str:
    layers = architecture.get("layers", [])
    if _should_use_data_flow_layout(layers):
        return _generate_data_flow_drawio_xml(architecture)

    support_layers = [layer for layer in layers if any(keyword in layer.get("name", "") for keyword in ["支撑", "存储", "治理", "公共"])]
    domain_layers = [layer for layer in layers if layer not in support_layers]
    if not domain_layers:
        return _generate_banded_drawio_xml(architecture, diagram_type="数据架构图")

    page_width = 1800
    margin = 30
    gap = 14
    root, graph_model, root_elem = _new_drawio_document(page_width)
    cell_counter = 2
    columns = min(3, max(1, len(domain_layers)))
    column_width = int((page_width - margin * 2 - gap * (columns - 1)) / columns)
    style_by_layer_id = {id(layer): style for layer, style in zip(layers, _styles_for_layers(layers, "数据架构图"))}

    y = margin
    for row_start in range(0, len(domain_layers), columns):
        row_layers = domain_layers[row_start:row_start + columns]
        row_height = max(_estimate_data_domain_height(layer, column_width) for layer in row_layers)
        x = margin
        for offset, layer in enumerate(row_layers):
            index = row_start + offset
            style = style_by_layer_id[id(layer)]
            palette = _palette_from_style(style)
            _append_cell(
                root_elem,
                f"data_domain_box_{cell_counter}",
                "",
                f"rounded=0;whiteSpace=wrap;html=1;fillColor=none;strokeWidth=2;strokeColor={style['border']};",
                x,
                y,
                column_width,
                row_height,
            )
            cell_counter += 1
            _append_cell(
                root_elem,
                f"data_domain_header_{cell_counter}",
                layer.get("name", ""),
                f"rounded=0;whiteSpace=wrap;html=1;fontStyle=1;align=center;verticalAlign=middle;fillColor={style['label_fill']};strokeColor={style['label_stroke']};strokeWidth=1;",
                x,
                y,
                column_width,
                38,
            )
            cell_counter += 1
            section_y = y + 52
            for section in layer.get("sections", []):
                section_height = _estimate_section_height(section, column_width - 24, layer.get("name", ""))
                cell_counter = _append_section_with_items(
                    root_elem,
                    cell_counter,
                    section,
                    x + 12,
                    section_y,
                    column_width - 24,
                    section_height,
                    palette,
                    diagram_type="数据架构图",
                )
                section_y += section_height + 10
            x += column_width + gap
        y += row_height + 18
    for support_index, layer in enumerate(support_layers):
        style = style_by_layer_id[id(layer)]
        band_height = _estimate_layer_height(layer, page_width - margin * 2) + 8
        _append_cell(
            root_elem,
            f"data_support_box_{cell_counter}",
            "",
            f"rounded=0;whiteSpace=wrap;html=1;fillColor=none;strokeWidth=2;strokeColor={style['border']};",
            margin,
            y,
            page_width - margin * 2,
            band_height,
        )
        cell_counter += 1
        _append_cell(
            root_elem,
            f"data_support_header_{cell_counter}",
            layer.get("name", ""),
            f"rounded=0;whiteSpace=wrap;html=1;fontStyle=1;align=center;verticalAlign=middle;fillColor={style['label_fill']};strokeColor={style['label_stroke']};strokeWidth=1;",
            margin,
            y,
            page_width - margin * 2,
            34,
        )
        cell_counter += 1
        layouts = _layout_sections(layer.get("sections", []), margin + 12, y + 48, page_width - margin * 2 - 24, band_height - 60, layer.get("name", ""))
        for section_index, (section, (sx, sy, sw, sh)) in enumerate(zip(layer.get("sections", []), layouts)):
            cell_counter = _append_section_with_items(
                root_elem,
                cell_counter,
                section,
                sx,
                sy,
                sw,
                sh,
                _palette_from_style(style),
                diagram_type="数据架构图",
            )
        y += band_height + 14

    graph_model.set("pageHeight", str(y + margin))
    return ET.tostring(root, encoding="unicode")


def _generate_data_flow_drawio_xml(architecture: dict[str, Any]) -> str:
    layers = architecture.get("layers", [])
    page_width = 1800
    margin = 24
    label_width = 70
    label_gap = 16
    row_gap = 20
    content_x = margin + label_width + label_gap
    content_width = page_width - content_x - margin
    visual_layers = list(reversed(layers))
    row_heights = [_estimate_data_flow_band_height(layer, content_width) for layer in visual_layers]
    page_height = margin * 2 + sum(row_heights) + max(0, len(row_heights) - 1) * row_gap
    root, graph_model, root_elem = _new_drawio_document(page_width, page_height)
    cell_counter = 2
    styles = {id(layer): style for layer, style in zip(layers, _styles_for_layers(layers, "数据架构图"))}
    _append_cell(
        root_elem,
        f"data_flow_bg_{cell_counter}",
        "",
        "rounded=0;whiteSpace=wrap;html=1;fillColor=#ffffff;strokeColor=none;",
        0,
        0,
        page_width,
        page_height,
    )
    cell_counter += 1
    y = margin
    row_positions: list[tuple[int, int]] = []
    for layer in visual_layers:
        style = styles[id(layer)]
        palette = _palette_from_style(style)
        row_height = row_heights[len(row_positions)]
        row_positions.append((y, row_height))
        _append_cell(
            root_elem,
            f"data_flow_side_{cell_counter}",
            layer.get("name", ""),
            (
                "rounded=0;whiteSpace=wrap;html=1;fontStyle=1;align=center;verticalAlign=middle;"
                f"rotation=270;fillColor={style['label_fill']};strokeColor={style['label_stroke']};strokeWidth=1;"
            ),
            margin,
            y,
            label_width,
            row_height,
        )
        cell_counter += 1
        _append_cell(
            root_elem,
            f"data_flow_row_{cell_counter}",
            "",
            f"rounded=0;whiteSpace=wrap;html=1;fillColor={style['label_fill']};strokeWidth=2;strokeColor={style['border']};",
            content_x,
            y,
            content_width,
            row_height,
        )
        cell_counter += 1
        cell_counter = _append_data_flow_layer_content(
            root_elem,
            cell_counter,
            layer,
            content_x + 18,
            y + 18,
            content_width - 36,
            row_height - 36,
            palette,
        )
        y += row_height + row_gap

    for index in range(len(row_positions) - 1):
        upper_y, upper_height = row_positions[index]
        lower_y, _ = row_positions[index + 1]
        arrow_height = max(28, min(42, lower_y - (upper_y + upper_height) - 6))
        _append_cell(
            root_elem,
            f"data_flow_arrow_{cell_counter}",
            "",
            (
                "shape=singleArrow;whiteSpace=wrap;html=1;direction=north;"
                "fillColor=#ffd966;strokeColor=#d6b656;strokeWidth=1;"
            ),
            content_x + content_width // 2 - 24,
            upper_y + upper_height + 2,
            48,
            arrow_height,
        )
        cell_counter += 1

    graph_model.set("pageHeight", str(page_height))
    return ET.tostring(root, encoding="unicode")


def _append_section_with_items(
    root_elem: ET.Element,
    cell_counter: int,
    section: dict[str, Any],
    x: int,
    y: int,
    width: int,
    height: int,
    palette: dict[str, str],
    diagram_type: str = "",
) -> int:
    if section.get("section_type") == "container" and not section.get("items"):
        _append_cell(
            root_elem,
            f"section_container_{cell_counter}",
            section.get("title", ""),
            (
                "rounded=1;whiteSpace=wrap;html=1;fontStyle=1;align=center;verticalAlign=middle;arcSize=6;"
                f"fontSize=12;strokeWidth=1;fillColor={palette['section']};strokeColor={palette['border']};"
            ),
            x,
            y,
            width,
            height,
        )
        return cell_counter + 1

    _append_cell(
        root_elem,
        f"section_box_{cell_counter}",
        "",
        f"rounded=0;whiteSpace=wrap;html=1;fillColor=#ffffff;strokeColor={palette['border']};strokeWidth=1;",
        x,
        y,
        width,
        height,
    )
    cell_counter += 1
    _append_cell(
        root_elem,
        f"section_header_{cell_counter}",
        section.get("title", ""),
        f"rounded=0;whiteSpace=wrap;html=1;fontStyle=1;align=center;verticalAlign=middle;strokeWidth=1;fillColor={palette['header']};strokeColor={palette['border']};",
        x,
        y,
        width,
        28,
    )
    cell_counter += 1
    card_layouts = _layout_cards(section.get("items", []), x + 8, y + 38, width - 16, height - 44, "")
    for item, (cx, cy, cw, ch) in zip(section.get("items", []), card_layouts):
        _append_cell(
            root_elem,
            f"item_{cell_counter}",
            item,
            (
                "rounded=1;whiteSpace=wrap;html=1;align=center;verticalAlign=middle;arcSize=10;"
                f"fontSize=12;strokeWidth=1;fillColor={palette['card']};strokeColor={palette['stroke']};"
            ),
            cx,
            cy,
            cw,
            ch,
        )
        cell_counter += 1
    return cell_counter


def _estimate_functional_system_height(layer: dict[str, Any], width: int) -> int:
    sections = layer.get("sections", [])
    if not sections:
        return 120
    rows = _group_sections_for_layout(sections, width - 24, layer.get("name", ""))
    content_height = sum(max(_estimate_section_height(section, section_width, layer.get("name", "")) for section, section_width in row) for row in rows)
    content_height += max(0, len(rows) - 1) * 10
    return max(330, content_height + 68)


def _estimate_functional_column_height(layer: dict[str, Any], width: int) -> int:
    total = 52
    for section in layer.get("sections", []):
        total += _estimate_section_height(section, width - 24, layer.get("name", "")) + 10
    return max(620, total)


def _estimate_functional_band_height(layer: dict[str, Any], width: int) -> int:
    if _all_container_sections(layer.get("sections", [])):
        return max(108, _estimate_container_grid_height(len(layer.get("sections", [])), width - 28) + 24)
    return max(180, _estimate_layer_height(layer, width - 28) + 10)


def _all_container_sections(sections: list[dict[str, Any]]) -> bool:
    return bool(sections) and all(section.get("section_type") == "container" and not section.get("items") for section in sections)


def _estimate_container_grid_height(count: int, width: int) -> int:
    if count <= 0:
        return 70
    columns = min(count, 5)
    if width / columns < 210:
        columns = max(1, int(width // 210))
    rows = (count + columns - 1) // columns
    return rows * 54 + max(0, rows - 1) * 10


def _layout_container_sections(
    sections: list[dict[str, Any]],
    x: int,
    y: int,
    width: int,
    height: int,
) -> list[tuple[int, int, int, int]]:
    count = len(sections)
    if count == 0:
        return []
    gap = 10
    columns = min(count, 5)
    if width / columns < 210:
        columns = max(1, int(width // 210))
    rows = (count + columns - 1) // columns
    card_height = min(54, max(42, int((height - gap * max(0, rows - 1)) / rows)))
    card_width = int((width - gap * (columns - 1)) / columns)
    layouts: list[tuple[int, int, int, int]] = []
    for index, _ in enumerate(sections):
        row = index // columns
        col = index % columns
        layouts.append((x + col * (card_width + gap), y + row * (card_height + gap), card_width, card_height))
    return layouts


def _estimate_cards_block_height(items: list[str], width: int, layer_name: str) -> int:
    if not items:
        return 40
    columns, card_height = _choose_card_layout(items, width, layer_name)
    rows = (len(items) + columns - 1) // columns
    return rows * card_height + max(0, rows - 1) * 8


def _should_use_data_flow_layout(layers: list[dict[str, Any]]) -> bool:
    if len(layers) < 3 or len(layers) > 6:
        return False
    names = "".join(layer.get("name", "") for layer in layers)
    return (
        "持久化" in names
        and "内部数据源" in names
        and any(keyword in names for keyword in ["应用成果", "成果数据", "输出"])
    )


def _estimate_data_flow_band_height(layer: dict[str, Any], width: int) -> int:
    sections = layer.get("sections", [])
    if not sections:
        return 115
    if len(sections) == 1 and any(keyword in layer.get("name", "") for keyword in ["持久化", "存储"]):
        return max(120, 56 + _estimate_storage_items_height(len(sections[0].get("items", [])), width))
    if len(sections) <= 2:
        columns = len(sections)
        section_width = int((width - 18 * max(0, columns - 1)) / columns)
        return max(130, 28 + max(_estimate_section_height(section, section_width, layer.get("name", "")) for section in sections))
    rows = _group_sections_for_layout(sections, width, layer.get("name", ""))
    return max(
        130,
        sum(max(_estimate_section_height(section, section_width, layer.get("name", "")) for section, section_width in row) for row in rows)
        + max(0, len(rows) - 1) * 8
        + 10,
    )


def _estimate_storage_items_height(count: int, width: int) -> int:
    if count <= 0:
        return 64
    columns = min(count, 6)
    if width / columns < 150:
        columns = max(1, int(width // 150))
    rows = (count + columns - 1) // columns
    return rows * 68 + max(0, rows - 1) * 10


def _append_data_flow_layer_content(
    root_elem: ET.Element,
    cell_counter: int,
    layer: dict[str, Any],
    x: int,
    y: int,
    width: int,
    height: int,
    palette: dict[str, str],
) -> int:
    sections = layer.get("sections", [])
    if not sections:
        return cell_counter
    if len(sections) == 1 and any(keyword in layer.get("name", "") for keyword in ["持久化", "存储"]):
        section = sections[0]
        _append_cell(
            root_elem,
            f"data_storage_header_{cell_counter}",
            section.get("title", ""),
            f"rounded=0;whiteSpace=wrap;html=1;fontStyle=1;align=center;verticalAlign=middle;fillColor={palette['header']};strokeColor={palette['border']};strokeWidth=1;",
            x,
            y,
            width,
            28,
        )
        cell_counter += 1
        items = section.get("items", [])
        gap = 34
        columns = min(max(1, len(items)), 6)
        item_width = int((width - gap * (columns - 1)) / columns)
        rows = max(1, (len(items) + columns - 1) // columns)
        item_height = max(64, int((height - 48 - max(0, rows - 1) * 10) / rows))
        item_y = y + 42
        for index, item in enumerate(items):
            cx = x + (index % columns) * (item_width + gap)
            cy = item_y + (index // columns) * (item_height + 10)
            _append_cell(
                root_elem,
                f"data_storage_item_{cell_counter}",
                item,
                (
                    "shape=cylinder3d;whiteSpace=wrap;html=1;boundedLbl=1;backgroundOutline=1;size=15;"
                    f"fontSize=12;align=center;verticalAlign=middle;fillColor={palette['card']};strokeColor={palette['stroke']};strokeWidth=1;"
                ),
                cx,
                cy,
                item_width,
                item_height,
            )
            cell_counter += 1
        return cell_counter
    if len(sections) <= 2:
        gap = 18
        section_width = int((width - gap * (len(sections) - 1)) / len(sections))
        for index, section in enumerate(sections):
            sx = x + index * (section_width + gap)
            cell_counter = _append_section_with_items(
                root_elem,
                cell_counter,
                section,
                sx,
                y,
                section_width,
                height,
                palette,
                diagram_type="数据架构图",
            )
        return cell_counter
    layouts = _layout_sections(sections, x, y, width, height, layer.get("name", ""))
    for section, (sx, sy, sw, sh) in zip(sections, layouts):
        cell_counter = _append_section_with_items(
            root_elem,
            cell_counter,
            section,
            sx,
            sy,
            sw,
            sh,
            palette,
            diagram_type="数据架构图",
        )
    return cell_counter


def _technical_side_label_width(labels: list[str]) -> int:
    if not labels:
        return 0
    longest = max(len(label) for label in labels)
    return min(120, max(72, 54 + longest * 4))


def _technical_side_label_heights(labels: list[str], available_height: int, gap: int) -> list[int]:
    if not labels:
        return []
    raw_heights = [max(92, min(190, 70 + len(label) * 10)) for label in labels]
    total = sum(raw_heights) + gap * (len(labels) - 1)
    if total <= available_height:
        return raw_heights

    shrinkable = sum(max(0, height - 82) for height in raw_heights)
    overflow = total - available_height
    if shrinkable <= 0:
        return raw_heights
    adjusted: list[int] = []
    for height in raw_heights:
        shrink = int(overflow * max(0, height - 82) / shrinkable)
        adjusted.append(max(82, height - shrink))
    while sum(adjusted) + gap * (len(labels) - 1) > available_height and any(height > 82 for height in adjusted):
        index = max(range(len(adjusted)), key=lambda item: adjusted[item])
        adjusted[index] -= 1
    return adjusted


def _estimate_data_domain_height(layer: dict[str, Any], width: int) -> int:
    total = 52
    for section in layer.get("sections", []):
        total += _estimate_section_height(section, width - 24, layer.get("name", "")) + 10
    return max(360, total)


def validate_drawio_layout(xml_text: str) -> list[str]:
    errors: list[str] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        return [f"xml_parse_error:{exc}"]

    graph_model = root.find("./diagram/mxGraphModel")
    graph_root = root.find("./diagram/mxGraphModel/root")
    if graph_model is None or graph_root is None:
        return ["missing_mxGraphModel_or_root"]

    page_width = float(graph_model.get("pageWidth", "0") or 0)
    page_height = float(graph_model.get("pageHeight", "0") or 0)
    for cell in graph_root.findall("mxCell"):
        if cell.get("vertex") != "1":
            continue
        geometry = cell.find("mxGeometry")
        if geometry is None:
            continue
        x = float(geometry.get("x", "0") or 0)
        y = float(geometry.get("y", "0") or 0)
        width = float(geometry.get("width", "0") or 0)
        height = float(geometry.get("height", "0") or 0)
        cell_id = cell.get("id", "unknown")
        if page_width and x + width > page_width:
            errors.append(f"cell_outside_page_width:{cell_id}")
        if page_height and y + height > page_height:
            errors.append(f"cell_outside_page_height:{cell_id}")

        value = _strip_drawio_html(cell.get("value", "") or "")
        style = _parse_drawio_style(cell.get("style", "") or "")
        if not value or style.get("rotation") in {"90", "270"}:
            continue
        style_font_size = _style_font_size(style)
        font_sizes = [style_font_size] if style_font_size is not None else []
        font_sizes.extend(size for size in (12, 11, 10, 9) if size not in font_sizes)
        fits = False
        for font_size in font_sizes:
            lines = _estimated_wrapped_lines(value, width, font_size)
            if cell_id.startswith("label_conn_") and font_size <= 8 and style.get("fillColor") == "none":
                needed_height = lines * (font_size + 2)
            else:
                needed_height = lines * (font_size + 4) + 6
            if needed_height <= height + 1:
                fits = True
                break
        if not fits:
            errors.append(f"text_overflow:{cell_id}:{value[:24]}")
    return errors


def _style_font_size(style: dict[str, str]) -> int | None:
    raw = style.get("fontSize")
    if raw is None:
        return None
    try:
        value = int(float(raw))
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None


def validate_drawio_content_against_architecture(xml_text: str, architecture: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        return [f"xml_parse_error:{exc}"]

    graph_root = root.find("./diagram/mxGraphModel/root")
    if graph_root is None:
        return ["missing_mxGraphModel_or_root"]

    rendered_labels: set[str] = set()
    rendered_joined = ""
    for cell in graph_root.findall("mxCell"):
        if cell.get("vertex") != "1":
            continue
        value = _strip_drawio_html(cell.get("value", "") or "")
        if value:
            normalized_value = _normalize_item_text(value)
            rendered_labels.add(normalized_value)
            rendered_joined += "\n" + normalized_value

    if architecture.get("diagram_type") in {"树型组成结构图", "系统/模块/功能组成结构图"}:
        for layer_index, layer in enumerate(architecture.get("layers", [])):
            for section_index, section in enumerate(layer.get("sections", [])):
                for item_index, item in enumerate(section.get("items", [])):
                    item_text = _normalize_text(item)
                    if item_text and item_text not in rendered_joined:
                        errors.append(f"missing_rendered_item:{layer_index}_{section_index}_{item_index}:{item_text}")
        return errors

    for layer_index, layer in enumerate(architecture.get("layers", [])):
        layer_name = _normalize_text(layer.get("name", ""))
        if layer_name and layer_name not in rendered_labels:
            errors.append(f"missing_rendered_layer:{layer_index}:{layer_name}")
        for section_index, section in enumerate(layer.get("sections", [])):
            section_title = _normalize_text(section.get("title", ""))
            if section_title and section_title not in rendered_labels:
                errors.append(f"missing_rendered_section:{layer_index}_{section_index}:{section_title}")
            for item_index, item in enumerate(section.get("items", [])):
                item_text = _normalize_text(item)
                if item_text and item_text not in rendered_joined:
                    errors.append(f"missing_rendered_item:{layer_index}_{section_index}_{item_index}:{item_text}")
    return errors


def _normalize_markdown(markdown_text: str) -> str:
    text = markdown_text.replace("\r\n", "\n")
    lines: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        line = re.sub(r"^#{1,6}\s*", "", line).strip()
        if line:
            lines.append(line)
    normalized_lines: list[str] = []
    for line in lines:
        if normalized_lines and _should_join(normalized_lines[-1], line):
            normalized_lines[-1] += line
        else:
            normalized_lines.append(line)
    return "\n".join(normalized_lines)


def _normalize_text(value: Any) -> str:
    text = str(value or "")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _normalize_item_text(value: Any) -> str:
    text = _normalize_text(value)
    text = re.sub(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fffA-Za-z0-9])", "", text)
    text = re.sub(r"(?<=[A-Za-z0-9\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])", "", text)
    text = text.replace("组 件", "组件").replace("功 能", "功能").replace("接 口", "接口")
    return text.strip("，。；; ")


def _should_join(previous: str, current: str) -> bool:
    if re.search(r"（\d+）$", previous):
        return True
    if previous.endswith(("的", "与", "和", "、", "，", "（", "(", "及", "全过", "互通", "扩", "提", "环", "村", "预警生")):
        return True
    if current.startswith(("手能力", "程的", "估结果", "间的", "缩容", "供", "境影响", "成等")):
        return True
    return False


def _infer_title(normalized: str) -> str:
    first_line = normalized.splitlines()[0]
    first_line = first_line.strip("。 ")
    if first_line in {"总体架构图", "技术架构图", "部署架构图", "数据架构图", "功能架构图"}:
        return first_line
    if "总体架构" in first_line:
        return "总体架构图"
    if "技术架构" in first_line:
        return "技术架构图"
    if "部署架构" in first_line:
        return "部署架构图"
    if "数据架构" in first_line:
        return "数据架构图"
    if "功能架构" in first_line:
        return "功能架构图"
    return "架构图"


def _infer_diagram_type(normalized: str, title: str) -> str:
    if title in {"总体架构图", "技术架构图", "部署架构图", "数据架构图", "功能架构图"}:
        return title
    if "总体架构" in normalized or "总体架构" in title:
        return "总体架构图"
    if "部署" in normalized:
        return "部署架构图"
    if "数据架构" in normalized:
        return "数据架构图"
    if "功能" in normalized:
        return "功能架构图"
    return "技术架构图"


def _extract_layers(normalized: str) -> list[ArchitectureLayer]:
    matches = list(re.finditer(r"(?m)^（(\d+)）([^\n]{2,40})$", normalized))
    if not matches:
        layer_pattern = r"（(\d+)）(" + "|".join(KNOWN_LAYER_NAMES) + r")"
        matches = list(re.finditer(layer_pattern, normalized))
    layers: list[ArchitectureLayer] = []
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(normalized)
        name = match.group(2).strip()
        content = normalized[start:end].strip()
        layers.append(_parse_layer(name, content))
    return layers


def _parse_layer(name: str, content: str) -> ArchitectureLayer:
    layer = ArchitectureLayer(name=name, description=_layer_summary(content), layer_type=_infer_layer_type(name))
    if name == "网络互联层":
        layer.sections = _parse_network_layer(content)
        return layer
    if name == "基础支撑层":
        layer.sections = [ArchitectureSection(title="基础设施", description=content, items=_extract_items(content), section_type="cards")]
        return layer

    sections = _parse_colon_sections(content)
    if sections:
        layer.sections = sections
    else:
        layer.sections = [ArchitectureSection(title=name, description=content, items=_extract_items(content), section_type="cards")]
    return layer


def _parse_colon_sections(content: str) -> list[ArchitectureSection]:
    pattern = re.compile(r"([^\n：:。]{2,40})[：:](.*?)(?=(?:[^\n：:。]{2,40}[：:])|$)", re.S)
    sections: list[ArchitectureSection] = []
    for match in pattern.finditer(content):
        title = re.sub(r"\s+", "", match.group(1)).strip("。")
        body = match.group(2).strip()
        if not title or title.startswith("包含") or title.startswith("提供"):
            continue
        if title == "模型资源":
            items = _extract_model_resource_items(body)
        else:
            items = _extract_items(body)
        if not items and "通过" in body:
            items = _extract_phrase_items(body)
        if not items:
            continue
        sections.append(ArchitectureSection(title=title, description=body, items=items, section_type="module"))
    return sections


def _parse_network_layer(content: str) -> list[ArchitectureSection]:
    explicit_sections = _parse_colon_sections(content)
    if explicit_sections:
        normalized_sections: list[ArchitectureSection] = []
        for section in explicit_sections:
            title = section.title
            if "通信" in title:
                title = "内部通信"
            elif "治理" in title:
                title = "服务治理"
            elif "接口" in title:
                title = "外部接口"
            normalized_sections.append(
                ArchitectureSection(
                    title=title,
                    description=section.description,
                    items=section.items,
                    section_type="cards",
                )
            )
        return normalized_sections

    sections: list[ArchitectureSection] = []
    communication_items = _find_ordered_keywords(content, ["RESTful API", "WebSocket", "gRPC", "RabbitMQ", "消息队列", "内部局域网"])
    if communication_items:
        sections.append(ArchitectureSection(title="内部通信", description=content, items=communication_items, section_type="cards"))
    governance_items = _find_ordered_keywords(content, ["Nacos注册服务发现", "智能负载均衡", "高可用性", "动态扩缩容", "熔断降级限流"])
    if governance_items:
        sections.append(ArchitectureSection(title="服务治理", description=content, items=governance_items, section_type="cards"))
    external_items = _extract_external_interfaces(content)
    if external_items:
        sections.append(ArchitectureSection(title="外部接口", description=content, items=external_items, section_type="cards"))
    if not sections:
        sections.append(ArchitectureSection(title="网络互联能力", description=content, items=_extract_items(content), section_type="cards"))
    return sections


def _find_ordered_keywords(content: str, keywords: list[str]) -> list[str]:
    found: list[tuple[int, str]] = []
    for keyword in keywords:
        index = content.find(keyword)
        if index >= 0:
            found.append((index, keyword))
    found.sort()
    seen: list[str] = []
    for _, keyword in found:
        if keyword not in seen:
            seen.append(keyword)
    return seen


def _extract_external_interfaces(content: str) -> list[str]:
    if "提供与" not in content:
        return []
    tail = content.split("提供与", 1)[1]
    tail = tail.split("接口", 1)[0]
    names = re.split(r"[、，,和及]", tail)
    items = [name.strip() for name in names if name.strip()]
    cleaned = []
    for item in items:
        value = item.replace("的接口", "接口").strip()
        cleaned.append(f"{value}接口" if not value.endswith("接口") else value)
    return cleaned


def _extract_items(content: str) -> list[str]:
    text = content
    text = re.split(r"(?:\n|。)\s*(?:右侧|侧边|跨层)标识", text, maxsplit=1)[0]
    for marker in ["包含", "包括", "提供", "具备", "集成", "还具备"]:
        if marker in text:
            text = text.split(marker, 1)[1]
            break
    text = re.sub(r"（[^）]*）", "", text)
    text = text.replace("等功能组件", "").replace("等功能", "").replace("等模型", "").replace("等能力", "")
    text = text.replace("等，", "，").replace("等。", "。")
    text = re.sub(r"(?<=[\u4e00-\u9fffA-Za-z0-9）)])等(?=、|，|。|；|;|,|$)", "", text)
    text = text.split("，支撑", 1)[0]
    text = text.split("，实现", 1)[0]
    text = text.split("，支持", 1)[0]
    text = text.split("，提供", 1)[0]
    text = text.split("，还具备", 1)[0]
    text = text.split("，是整个系统的底层基石", 1)[0]
    text = text.replace("CPU、GPU、内存、存储", "CPU/GPU/内存/存储")
    text = text.replace("Docker、Kubernetes", "Docker/Kubernetes")
    text = text.replace("Numpy、vLLM、Sklearn、DSPy、PyTorch", "Numpy/vLLM/Sklearn/DSPy/PyTorch")
    text = text.replace("以及城市、山地、村镇三类环境特征库", "城市环境特征库、山地环境特征库、村镇环境特征库")
    text = text.replace("下雨、下雪等天气特效数据", "下雨天气特效数据、下雪天气特效数据")
    text = text.replace("终端设备等基础软硬件设施", "终端设备")
    text = text.replace("终端设备基础软硬件设施", "终端设备")
    text = text.replace("等功能 组件", "").replace("等功能组 件", "").replace("等功能组件", "")
    parts = re.split(r"[、，,；;]\s*", text)
    items: list[str] = []
    for part in parts:
        cleaned = part.strip("：:。；;，, ")
        if not cleaned:
            continue
        if cleaned in {"功能组件", "模型", "能力", "资源", "模块", "子系统"}:
            continue
        if len(cleaned) > 28 and "服务" not in cleaned and "能力" not in cleaned and "模型" not in cleaned and "资源" not in cleaned and "数据" not in cleaned and "接口" not in cleaned:
            continue
        if cleaned not in items:
            items.append(cleaned)
    return items


def _extract_model_resource_items(content: str) -> list[str]:
    text = _normalize_text(content)
    text = re.sub(r"（[^）]*）", "", text)
    model_items: list[str] = []
    agent_items: list[str] = []

    if "智能体包括" in text:
        models_part, agents_part = text.split("智能体包括", 1)
        explicit_agent_split = True
    else:
        models_part, agents_part = text, ""
        explicit_agent_split = False

    for marker in ("包含", "包括", "集成", "提供"):
        if marker in models_part:
            models_part = models_part.split(marker, 1)[1]
            break
    normalized_models_part = models_part.split("等模型", 1)[0] if explicit_agent_split else models_part
    for part in re.split(r"[、，,；;]\s*", normalized_models_part):
        cleaned = part.strip("：:。；;，, ")
        if not cleaned:
            continue
        if explicit_agent_split:
            keep = "模型" in cleaned
        else:
            keep = True
        if keep and cleaned not in model_items:
            model_items.append(cleaned)

    if explicit_agent_split:
        agents_part = agents_part.split("等，还具备", 1)[0]
        agents_part = agents_part.split("等,还具备", 1)[0]
        agents_part = agents_part.split("，还具备", 1)[0]
        agents_part = agents_part.replace("等，", "，").replace("等。", "。")
        agents_part = re.sub(r"(?<=[\u4e00-\u9fffA-Za-z0-9）)])等(?=、|，|。|；|;|,|$)", "", agents_part)
        for part in re.split(r"[、，,；;]\s*", agents_part):
            cleaned = part.strip("：:。；;，, ")
            if cleaned and cleaned not in agent_items:
                agent_items.append(cleaned)

    return model_items + agent_items


def _repair_title(title: str) -> str:
    fixed = _normalize_text(title)
    fixed = re.sub(r"^资源封装为可调用的服务与功能模块.*", "", fixed)
    return fixed.strip("：:。 ")


def _repair_item(item: str) -> str:
    fixed = _normalize_item_text(item)
    fixed = fixed.replace("的接口", "接口")
    fixed = fixed.replace("服务组件", "服务")
    fixed = fixed.replace("能力组件", "能力")
    fixed = fixed.replace("RESTfulAPI", "RESTful API")
    fixed = fixed.replace("下雪天气特效数据", "下雪天气特效数据")
    fixed = fixed.replace("下雨天气特效数据", "下雨天气特效数据")
    fixed = fixed.replace("风险级判定", "风险等级判定")
    fixed = fixed.replace("山 地", "山地")
    fixed = fixed.replace("组 件", "")
    fixed = fixed.replace("终端设备等基础软硬件设施", "终端设备")
    fixed = fixed.replace("终端设备基础软硬件设施", "终端设备")
    fixed = fixed.replace("是整个系统的底层基石", "")
    return fixed.strip()


def _keep_item(item: str, layer_name: str, section_title: str) -> bool:
    if not item:
        return False
    if any(re.search(pattern, item) for pattern in NOISE_ITEM_PATTERNS):
        return False
    if len(item) == 1:
        return False
    if layer_name == "网络互联层":
        return any(
            keyword in item
            for keyword in [
                "API",
                "Socket",
                "gRPC",
                "Kafka",
                "Nacos",
                "接口",
                "局域网",
                "消息",
                "队列",
                "总线",
                "注册",
                "发现",
                "负载",
                "熔断",
                "限流",
                "灰度",
                "链路",
                "追踪",
                "高可用",
                "扩缩容",
            ]
        )
    if item in PROPERTY_LIKE_ITEMS:
        return False
    if layer_name == "基础支撑层":
        return any(keyword in item for keyword in ["系统", "服务器", "数据库", "网络", "终端", "资源", "容器", "中间件", "存储", "阵列", "安全", "防护", "设备", "工作站"])
    if "基础地理空间数据" in section_title and item in {"以及城市", "城市"}:
        return False
    return True


def _repair_section_items(section_title: str, items: list[str]) -> list[str]:
    repaired: list[str] = []
    has_env_cluster = any(
        item in {"以及城市", "城市", "山地", "村镇三类环境特征库", "村镇环境特征库"}
        or item.endswith("环境特征库")
        for item in items
    )
    has_weather_cluster = any(item in {"天气特效数据", "下雨", "下雪", "下雪特效数据", "下雨天气特效数据", "下雪天气特效数据"} for item in items)

    for item in items:
        if item in {"以及城市", "城市", "山地", "村镇三类环境特征库", "村镇环境特征库", "天气特效数据", "下雨", "下雪特效数据"}:
            continue
        repaired.append(item)

    if has_env_cluster:
        repaired.extend(["城市环境特征库", "山地环境特征库", "村镇环境特征库"])
    if has_weather_cluster:
        repaired.extend(["下雨天气特效数据", "下雪天气特效数据"])
    return _dedupe_preserve_order(repaired)


def _split_compound_item(item: str) -> list[str]:
    if not item:
        return []
    if "。" not in item:
        return _split_shared_suffix_item(item)

    parts: list[str] = []
    for part in re.split(r"。+", item):
        cleaned = part.strip("：:；;，, ")
        if not cleaned:
            continue
        match = re.search(r"(?:包括|包含)(.+)$", cleaned)
        if match:
            cleaned = match.group(1).strip("：:；;，, ")
        parts.extend(_split_shared_suffix_item(cleaned))
    return parts or [item]


def _split_shared_suffix_item(item: str) -> list[str]:
    if "和" in item and item.endswith("天气特效数据") and "环境特征库" in item:
        left, right = item.rsplit("和", 1)
        return [left, right]
    return [item]


def _canonical_section_items(section_title: str, items: list[str]) -> list[str]:
    repaired = [_repair_item(item) for item in items]
    repaired = _repair_section_items(section_title, repaired)
    return _dedupe_preserve_order([item for item in repaired if item])


def _item_is_grounded(item: str, source_text: str) -> bool:
    item_key = _grounding_key(_repair_item(item))
    source_key = _grounding_key(_normalize_text(source_text))
    if not item_key:
        return False
    item_variants = {
        item_key,
        re.sub(r"(数据库导入|数据导入|导入功能|导入|收集导入|收集|展示|设置|算法|组件|服务|模块|能力|环境|架构|图表库|数据库|仓库|要素)$", "", item_key),
        re.sub(r"组件。.*$", "组件", item_key),
        re.sub(r"服务。.*$", "服务", item_key),
    }
    if any(variant and variant in source_key for variant in item_variants):
        return True
    aliases = {
        "作战群任务解析模型": "作战群（营级）任务解析模型",
        "智能博弈推演平台系统接口": "智能博弈推演平台系统的接口",
        "Web服务器": "Web服务器",
        "Web应用前端": "Web应用前端",
    }
    alias = aliases.get(item_key)
    return bool(alias and _grounding_key(alias) in source_key)


def _grounding_key(text: str) -> str:
    key = re.sub(r"\s+", "", text)
    key = key.replace("（", "(").replace("）", ")")
    key = re.sub(r"[()（）/\\_\\-、，,。；;：:《》<>“”\"'·]", "", key)
    key = key.replace("的", "")
    key = key.replace("架构", "")
    return key


def _section_items_grounded(section: dict[str, Any], source_text: str) -> bool:
    items = section.get("items", [])
    if not items:
        return False
    grounded = sum(1 for item in items if _item_is_grounded(item, source_text))
    return grounded >= max(1, len(items) // 2)


def _is_valid_section_title(title: str) -> bool:
    title = _normalize_text(title)
    if 2 <= len(title) <= 30 and not any(re.search(pattern, title) for pattern in NOISE_ITEM_PATTERNS):
        return True
    if any(hint in title for hint in SECTION_TYPE_HINTS):
        return True
    return title.endswith(("数据", "能力", "设施"))


def _dedupe_preserve_order(items: list[str]) -> list[str]:
    result: list[str] = []
    for item in items:
        if item not in result:
            result.append(item)
    return result


def _normalize_label_for_duplicate_check(value: str) -> str:
    text = re.sub(r"\s+", "", str(value))
    for char in "，,。；;：:、/\\_-（）()《》<>“”\"'·":
        text = text.replace(char, "")
    return text


def _filter_layers_for_diagram_type(layers: list[dict[str, Any]], diagram_type: str) -> list[dict[str, Any]]:
    layer_map = {
        "总体架构图": ["能力生成层", "服务供给层", "网络互联层", "资源要素层", "基础支撑层"],
        "技术架构图": ["能力生成层", "服务供给层", "网络互联层", "资源要素层", "基础支撑层"],
        "部署架构图": ["服务供给层", "网络互联层", "基础支撑层"],
        "数据架构图": ["资源要素层", "网络互联层", "服务供给层"],
        "功能架构图": ["能力生成层", "服务供给层"],
    }
    selected_names = layer_map.get(diagram_type, layer_map["技术架构图"])
    filtered: list[dict[str, Any]] = []
    for layer in layers:
        if layer.get("name") not in selected_names:
            continue
        layer_copy = {
            "name": layer.get("name", ""),
            "description": layer.get("description", ""),
            "layer_type": layer.get("layer_type", "generic"),
            "sections": [],
        }
        for section in layer.get("sections", []):
            if _keep_section_for_diagram_type(section, layer.get("name", ""), diagram_type):
                layer_copy["sections"].append(section)
        if layer_copy["sections"]:
            filtered.append(layer_copy)
    return filtered


def _keep_section_for_diagram_type(section: dict[str, Any], layer_name: str, diagram_type: str) -> bool:
    title = section.get("title", "")
    if diagram_type == "功能架构图":
        return layer_name in {"能力生成层", "服务供给层"} and any(key in title for key in ["分系统", "服务"])
    if diagram_type == "部署架构图":
        if layer_name == "服务供给层":
            return "服务" in title
        if layer_name in {"网络互联层", "基础支撑层"}:
            return True
        return False
    if diagram_type == "数据架构图":
        if layer_name == "资源要素层":
            return True
        if layer_name == "网络互联层":
            return title in {"内部通信", "外部接口"}
        if layer_name == "服务供给层":
            return any(key in title for key in ["模型库", "评估", "公共服务"])
        return False
    return True


def _extract_phrase_items(content: str) -> list[str]:
    parts = re.split(r"[，。]", content)
    return [part.strip() for part in parts if 1 < len(part.strip()) < 30]


def _layer_summary(content: str) -> str:
    first_sentence = re.split(r"[。]", content, maxsplit=1)[0].strip()
    first_sentence = re.split(r"[^\n：:。]{2,40}[：:]", first_sentence, maxsplit=1)[0].strip()
    return first_sentence


def _clean_layer_description_for_markdown(description: str) -> str:
    cleaned = _normalize_text(description)
    cleaned = re.split(r"[^\n：:。]{2,40}[：:]", cleaned, maxsplit=1)[0].strip()
    return cleaned.strip("。 ")


def _infer_layer_type(name: str) -> str:
    if "能力" in name:
        return "ability"
    if "服务" in name:
        return "service"
    if "网络" in name:
        return "network"
    if "资源" in name:
        return "resource"
    if "基础" in name:
        return "base"
    return "generic"


def _style_for_layer(layer_name: str, diagram_type: str, layer_index: int) -> dict[str, str]:
    if diagram_type == "总体架构图":
        if layer_name in LAYER_STYLE_MAP:
            return LAYER_STYLE_MAP[layer_name]
        return _overall_extra_style_for_name(layer_name, layer_index)
    if layer_name in LAYER_STYLE_MAP:
        return LAYER_STYLE_MAP.get(layer_name, LAYER_STYLE_MAP["服务供给层"])
    if diagram_type == "技术架构图":
        return _technical_style_for_name(layer_name, layer_index)
    if diagram_type == "数据架构图":
        return _data_style_for_name(layer_name, layer_index)
    if diagram_type == "部署架构图":
        return _deployment_style_for_name(layer_name, layer_index)
    styles = DIAGRAM_TYPE_STYLE_MAP.get(diagram_type)
    if styles:
        return styles[layer_index % len(styles)]
    return LAYER_STYLE_MAP["服务供给层"]


def _styles_for_layers(layers: list[dict[str, Any]], diagram_type: str) -> list[dict[str, str]]:
    """Assign top-level layer colors without repeating while a palette is available."""
    palette = _style_palette_for_diagram_type(diagram_type)
    used: set[tuple[str, str, str]] = set()
    assigned: list[dict[str, str]] = []
    for layer_index, layer in enumerate(layers):
        candidate = _style_for_layer(layer.get("name", ""), diagram_type, layer_index)
        key = _style_identity(candidate)
        if key in used:
            candidate = _first_unused_style(_extra_style_palette(), used, layer_index)
            if _style_identity(candidate) in used:
                candidate = _first_unused_style(palette, used, layer_index)
            key = _style_identity(candidate)
        assigned.append(candidate)
        used.add(key)
    return assigned


def _style_palette_for_diagram_type(diagram_type: str) -> list[dict[str, str]]:
    palette: list[dict[str, str]] = []
    if diagram_type == "总体架构图":
        palette.extend(LAYER_STYLE_MAP.values())
    palette.extend(DIAGRAM_TYPE_STYLE_MAP.get(diagram_type, []))
    palette.extend(EXTENDED_SECTION_STYLE_PALETTE)
    deduped: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()
    for style in palette:
        key = _style_identity(style)
        if key in seen:
            continue
        deduped.append(style)
        seen.add(key)
    return deduped or [LAYER_STYLE_MAP["服务供给层"]]


def _extra_style_palette() -> list[dict[str, str]]:
    return EXTENDED_SECTION_STYLE_PALETTE or [LAYER_STYLE_MAP["服务供给层"]]


def _first_unused_style(
    palette: list[dict[str, str]],
    used: set[tuple[str, str, str]],
    start_index: int,
) -> dict[str, str]:
    for offset in range(len(palette)):
        style = palette[(start_index + offset) % len(palette)]
        if _style_identity(style) not in used:
            return style
    return palette[start_index % len(palette)]


def _style_identity(style: dict[str, str]) -> tuple[str, str, str]:
    return (
        style.get("border", ""),
        style.get("section_stroke", ""),
        style.get("card_stroke", ""),
    )


def _overall_extra_style_for_name(name: str, index: int) -> dict[str, str]:
    if any(keyword in name for keyword in ["安全", "审计", "权限"]):
        return LAYER_STYLE_MAP["基础支撑层"]
    if any(keyword in name for keyword in ["运维", "监管", "监控"]):
        return LAYER_STYLE_MAP["网络互联层"]
    if any(keyword in name for keyword in ["数据", "资源", "模型"]):
        return LAYER_STYLE_MAP["资源要素层"]
    return EXTENDED_SECTION_STYLE_PALETTE[index % len(EXTENDED_SECTION_STYLE_PALETTE)]


def _palette_from_style(style: dict[str, str]) -> dict[str, str]:
    return {
        "border": style["section_stroke"],
        "header": style["section_fill"],
        "section": style["section_fill"],
        "card": style["card_fill"],
        "stroke": style["card_stroke"],
    }


def _section_style_for_diagram_type(
    section_title: str,
    layer_name: str,
    diagram_type: str,
    layer_index: int,
    section_index: int,
) -> dict[str, str]:
    if diagram_type == "总体架构图":
        return _extended_section_style_for_key(f"{diagram_type}|{layer_name}|{section_title}", layer_index, section_index)
    if diagram_type in {"功能架构图", "部署架构图"}:
        return _extended_section_style_for_key(f"{diagram_type}|{layer_name}|{section_title}", layer_index, section_index)
    if diagram_type == "技术架构图":
        semantic_style = _technical_style_for_name(f"{layer_name}{section_title}", layer_index + section_index)
        if semantic_style != DIAGRAM_TYPE_STYLE_MAP["技术架构图"][0]:
            return semantic_style
        return _extended_section_style_for_key(f"{diagram_type}|{layer_name}|{section_title}", layer_index, section_index)
    if diagram_type == "数据架构图":
        semantic_style = _data_style_for_name(f"{layer_name}{section_title}", layer_index + section_index)
        if semantic_style != DIAGRAM_TYPE_STYLE_MAP["数据架构图"][layer_index % (len(DIAGRAM_TYPE_STYLE_MAP["数据架构图"]) - 1)]:
            return semantic_style
        return _extended_section_style_for_key(f"{diagram_type}|{layer_name}|{section_title}", layer_index, section_index)
    if diagram_type == "部署架构图":
        return _deployment_style_for_name(f"{layer_name}{section_title}", layer_index + section_index)
    styles = DIAGRAM_TYPE_STYLE_MAP.get(diagram_type, [LAYER_STYLE_MAP["服务供给层"]])
    return styles[(layer_index + section_index) % len(styles)]


def _extended_section_style_for_key(key: str, layer_index: int, section_index: int) -> dict[str, str]:
    seed = sum((position + 1) * ord(char) for position, char in enumerate(key))
    index = (seed + layer_index * 7 + section_index * 11) % len(EXTENDED_SECTION_STYLE_PALETTE)
    return EXTENDED_SECTION_STYLE_PALETTE[index]


def _technical_style_for_name(name: str, index: int) -> dict[str, str]:
    styles = DIAGRAM_TYPE_STYLE_MAP["技术架构图"]
    if any(keyword in name for keyword in ["网关", "安全", "认证", "鉴权", "Nginx", "Kong"]):
        return styles[1]
    if any(keyword in name for keyword in ["算法", "模型", "推理", "训练", "智能"]):
        return styles[3]
    if any(keyword in name for keyword in ["数据", "存储", "Kafka", "日志", "接口", "协议"]):
        return styles[4]
    if any(keyword in name for keyword in ["微服务", "服务", "治理", "业务", "公共"]):
        return styles[2]
    return styles[0]


def _data_style_for_name(name: str, index: int) -> dict[str, str]:
    styles = DIAGRAM_TYPE_STYLE_MAP["数据架构图"]
    if any(keyword in name for keyword in ["支撑", "存储", "数据库", "治理", "共享", "公共"]):
        return styles[-1]
    if any(keyword in name for keyword in ["态势", "地理", "环境", "实时"]):
        return styles[0]
    if any(keyword in name for keyword in ["目标", "任务"]):
        return styles[1]
    if any(keyword in name for keyword in ["方案", "算法", "模型", "告警"]):
        return styles[2]
    if any(keyword in name for keyword in ["指令", "协同", "报告"]):
        return styles[3]
    if any(keyword in name for keyword in ["配置", "运维", "设备", "质量"]):
        return styles[4]
    if any(keyword in name for keyword in ["日志", "审计", "安全"]):
        return styles[5]
    return styles[index % (len(styles) - 1)]


def _deployment_style_for_name(name: str, index: int) -> dict[str, str]:
    styles = DIAGRAM_TYPE_STYLE_MAP["部署架构图"]
    if any(keyword in name for keyword in ["应用", "服务", "数据", "存储", "运维", "安全"]):
        return styles[1]
    return styles[0]


def _apply_render_profile(architecture: dict[str, Any]) -> dict[str, Any]:
    profiled = normalize_architecture_json(architecture)
    diagram_type = profiled.get("diagram_type", "")
    layout = profiled.setdefault("layout", {})

    if diagram_type == "技术架构图" and not layout.get("side_labels"):
        layout["side_labels"] = _derive_technical_side_labels(profiled)

    return profiled


def _derive_technical_side_labels(architecture: dict[str, Any]) -> list[str]:
    layers = architecture.get("layers", [])
    labels: list[str] = []
    for layer in layers:
        name = layer.get("name", "")
        if any(keyword in name for keyword in ["接入", "应用", "多端", "门户"]):
            labels.append("接入与呈现")
        elif any(keyword in name for keyword in ["网关", "安全", "认证"]):
            labels.append("网关与安全")
        elif any(keyword in name for keyword in ["服务", "治理", "中间件"]):
            labels.append("服务与治理")
        elif any(keyword in name for keyword in ["算法", "模型", "推理", "智能"]):
            labels.append("算法技术栈")
        elif any(keyword in name for keyword in ["数据", "存储", "接口"]):
            labels.append("数据与存储")
        elif any(keyword in name for keyword in ["运维", "监控", "观测", "发布"]):
            labels.append("运维与观测")
        elif any(keyword in name for keyword in ["协议", "规范"]):
            labels.append("协议与规范")
        else:
            labels.append(name[:8] or "技术域")
    return labels


def _card_style_for_diagram_type(style: dict[str, str], diagram_type: str, layer_name: str) -> str:
    shape = "rounded=1"
    if diagram_type == "部署架构图":
        shape = "shape=process;rounded=1"
    elif diagram_type == "技术架构图":
        shape = "rounded=1"
    elif diagram_type == "数据架构图":
        shape = "rounded=1"
    return (
        f"{shape};whiteSpace=wrap;html=1;align=center;verticalAlign=middle;arcSize=10;"
        f"fontSize=12;strokeWidth=1;fillColor={style['card_fill']};strokeColor={style['card_stroke']};"
    )


def _content_width_for_diagram_type(diagram_type: str, show_right_column: bool) -> int:
    if diagram_type == "总体架构图":
        return 910 if show_right_column else 980
    if diagram_type in {"功能架构图", "技术架构图", "数据架构图"}:
        return 1360 if show_right_column else 1480
    if diagram_type == "部署架构图":
        return 1320
    if show_right_column:
        return 910
    return 980


def _estimate_layer_height(layer: dict[str, Any], content_width: int = 910) -> int:
    name = layer["name"]
    sections = layer.get("sections", [])
    if not sections:
        return 110
    rows = _group_sections_for_layout(sections, content_width, name)
    gap = 10
    total = 0
    for row in rows:
        row_height = max(_estimate_section_height(section, width, name) for section, width in row)
        total += row_height
    total += max(0, len(rows) - 1) * gap
    return total + 30


def _estimate_compact_layer_height(
    layer: dict[str, Any],
    content_width: int,
    min_height: int = 110,
    vertical_padding: int = 28,
) -> int:
    sections = layer.get("sections", [])
    if not sections:
        return min_height
    rows = _group_sections_for_layout(sections, content_width, layer.get("name", ""))
    total = 0
    for row in rows:
        total += max(_estimate_section_height(section, section_width, layer.get("name", "")) for section, section_width in row)
    total += max(0, len(rows) - 1) * 8
    return max(min_height, total + vertical_padding)


def _layout_sections(
    sections: list[dict[str, Any]],
    x: int,
    y: int,
    width: int,
    height: int,
    layer_name: str,
) -> list[tuple[int, int, int, int]]:
    if not sections:
        return []
    if layer_name == "基础支撑层":
        return [(x, y, width, height)]
    section_gap = 10
    rows = _group_sections_for_layout(sections, width, layer_name)
    if height > 0:
        row_heights = _compute_row_heights(rows, height, layer_name)
    else:
        row_heights = [0 for _ in rows]
    layouts: list[tuple[int, int, int, int]] = []
    current_y = y
    for row, row_height in zip(rows, row_heights):
        current_x = x
        for _, section_width in row:
            layouts.append((current_x, current_y, section_width, row_height))
            current_x += section_width + section_gap
        current_y += row_height + section_gap
    return layouts


def _layout_cards(
    items: list[str],
    x: int,
    y: int,
    width: int,
    height: int,
    layer_name: str,
) -> list[tuple[int, int, int, int]]:
    if not items:
        return []
    gap = 8
    columns, card_height = _choose_card_layout(items, width, layer_name)
    rows = (len(items) + columns - 1) // columns
    card_width = int((width - gap * (columns - 1)) / columns)
    layouts: list[tuple[int, int, int, int]] = []
    for index, _ in enumerate(items):
        row = index // columns
        col = index % columns
        cx = x + col * (card_width + gap)
        cy = y + row * (card_height + gap)
        layouts.append((cx, cy, card_width, card_height))
    return layouts


def _estimate_section_height(section: dict[str, Any], width: int, layer_name: str) -> int:
    inner_width = max(60, width - 16)
    columns, card_height = _choose_card_layout(section.get("items", []), inner_width, layer_name)
    rows = max(1, (len(section.get("items", [])) + columns - 1) // columns)
    return 28 + 16 + rows * card_height + max(0, rows - 1) * 8


def _choose_card_layout(items: list[str], width: int, layer_name: str) -> tuple[int, int]:
    if not items:
        return 1, 28
    if layer_name == "基础支撑层":
        candidates = range(1, min(len(items), 8) + 1)
    elif layer_name == "网络互联层":
        candidates = range(1, min(len(items), 3) + 1)
    elif len(items) >= 10:
        candidates = range(1, 3)
    else:
        candidates = range(1, min(len(items), 3) + 1)

    best_columns = 1
    best_height = 42
    best_total = None
    gap = 8
    for columns in candidates:
        card_width = max(60, int((width - gap * (columns - 1)) / columns))
        max_lines = max(_estimate_text_lines(item, card_width) for item in items)
        card_height = max(40, 16 + max_lines * 16)
        rows = (len(items) + columns - 1) // columns
        total_height = rows * card_height + max(0, rows - 1) * gap
        penalty = total_height
        if card_width < 90:
            penalty += 1000
        if card_width < 140 and max_lines > 2:
            penalty += 200
        if best_total is None or penalty < best_total:
            best_total = penalty
            best_columns = columns
            best_height = card_height
    return best_columns, best_height


def _estimate_text_lines(text: str, card_width: int) -> int:
    chars_per_line = max(4, int(card_width // 10))
    return max(1, (len(text) + chars_per_line - 1) // chars_per_line)


def _parse_drawio_style(style_text: str) -> dict[str, str]:
    style: dict[str, str] = {}
    for part in style_text.split(";"):
        if "=" not in part:
            continue
        key, value = part.split("=", 1)
        style[key] = value
    return style


def _strip_drawio_html(value: str) -> str:
    text = re.sub(r"<br\s*/?>", "\n", value, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _estimated_wrapped_lines(text: str, width: float, font_size: float) -> int:
    if not text:
        return 0
    chars_per_line = max(3, int((width - 14) // max(7, font_size * 0.9)))
    explicit_lines = [line.strip() for line in text.splitlines() if line.strip()] or [text]
    return sum(max(1, (len(line) + chars_per_line - 1) // chars_per_line) for line in explicit_lines)


def _group_sections_for_layout(
    sections: list[dict[str, Any]],
    total_width: int,
    layer_name: str,
) -> list[list[tuple[dict[str, Any], int]]]:
    section_gap = 10
    count = len(sections)
    crowded = _is_crowded_layer(sections, layer_name)

    if count == 1:
        return [[(sections[0], total_width)]]

    if layer_name == "资源要素层":
        return [[(section, total_width)] for section in sections]

    single_row_width = int((total_width - section_gap * (count - 1)) / count)
    if count >= 4 and single_row_width < 160:
        row_width = int((total_width - section_gap) / 2)
        rows: list[list[tuple[dict[str, Any], int]]] = []
        for index in range(0, count, 2):
            pair = sections[index:index + 2]
            if len(pair) == 1:
                rows.append([(pair[0], total_width)])
            else:
                rows.append([(pair[0], row_width), (pair[1], row_width)])
        return rows

    if crowded and count >= 4:
        row_width = int((total_width - section_gap) / 2)
        rows: list[list[tuple[dict[str, Any], int]]] = []
        for index in range(0, count, 2):
            pair = sections[index:index + 2]
            if len(pair) == 1:
                rows.append([(pair[0], total_width)])
            else:
                rows.append([(pair[0], row_width), (pair[1], row_width)])
        return rows

    if crowded and count == 3:
        half = int((total_width - section_gap) / 2)
        return [
            [(sections[0], half), (sections[1], half)],
            [(sections[2], total_width)],
        ]

    return [[(section, single_row_width) for section in sections]]


def _is_crowded_layer(sections: list[dict[str, Any]], layer_name: str) -> bool:
    if layer_name == "资源要素层":
        return True
    max_items = max((len(section.get("items", [])) for section in sections), default=0)
    max_item_len = max((max((len(item) for item in section.get("items", [])), default=0) for section in sections), default=0)
    return max_items >= 8 or max_item_len >= 12


def _compute_row_heights(
    rows: list[list[tuple[dict[str, Any], int]]],
    total_height: int,
    layer_name: str,
) -> list[int]:
    gap = 10
    available = total_height - gap * (len(rows) - 1)
    min_heights = [
        max(_estimate_section_height(section, width, layer_name) for section, width in row)
        for row in rows
    ]
    minimum_total = sum(min_heights)
    if minimum_total >= available:
        return min_heights
    extra = available - minimum_total
    bonus_per_row = extra // len(rows)
    row_heights = [height + bonus_per_row for height in min_heights]
    row_heights[-1] += extra - bonus_per_row * len(rows)
    return row_heights


def _append_cell(
    root_elem: ET.Element,
    cell_id: str,
    value: str,
    style: str,
    x: int,
    y: int,
    width: int,
    height: int,
) -> None:
    cell = ET.SubElement(root_elem, "mxCell", id=cell_id, value=value, style=style, parent="1", vertex="1")
    ET.SubElement(
        cell,
        "mxGeometry",
        x=str(x),
        y=str(y),
        width=str(width),
        height=str(height),
        **{"as": "geometry"},
    )


def _append_edge(
    root_elem: ET.Element,
    cell_id: str,
    source_id: str,
    target_id: str,
    style: str,
    cell_counter: int,
) -> int:
    edge = ET.SubElement(
        root_elem,
        "mxCell",
        id=cell_id,
        value="",
        style=style,
        parent="1",
        source=source_id,
        target=target_id,
        edge="1",
    )
    ET.SubElement(edge, "mxGeometry", relative="1", **{"as": "geometry"})
    return cell_counter + 1
