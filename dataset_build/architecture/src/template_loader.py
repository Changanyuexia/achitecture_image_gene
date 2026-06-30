"""领域模板加载器（spec §5.2）。

支持 principle_mode：default（仅 framework_a）/ extended（叠加 framework_b）。
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Literal

import yaml

logger = logging.getLogger(__name__)


class TemplateLoadError(ValueError):
    pass


@dataclass(frozen=True)
class LeakageReview:
    status: str
    reviewer: str
    reviewed_at: str
    source_note: str = ""


@dataclass(frozen=True)
class LayerSpec:
    name: str
    focus: tuple[str, ...]
    extraction_hint: str
    module_categories: tuple[str, ...]
    module_examples: tuple[str, ...] = field(default_factory=tuple)
    aliases: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class LayerFlexibility:
    baseline_layer_count: int
    allowed_range: tuple[int, int]
    ordering_rule: str
    merge_rule: str


@dataclass(frozen=True)
class PrincipleItem:
    name: str
    definition: str
    manifestation: str


@dataclass(frozen=True)
class Principles:
    framework_a_name: str
    framework_a: tuple[PrincipleItem, ...]
    selection_rule: str
    optional_frameworks: dict | None = None


@dataclass(frozen=True)
class Skeleton:
    layer_flexibility: LayerFlexibility
    layers: tuple[LayerSpec, ...]
    principles: Principles


@dataclass(frozen=True)
class TemplateConfig:
    template_id: str
    schema_version: int
    enabled: bool
    domain: str
    diagram_type: str
    enforcement: str
    leakage_review: LeakageReview
    skeleton: Skeleton
    extraction_guidelines: tuple[str, ...]
    source_meta: dict
    compatibility_note: str = ""
    principle_mode: Literal["default", "extended"] = "default"

    def render_principles_for_prompt(self) -> dict:
        """按 principle_mode 渲染 principles 段。default 只露 framework_a。"""
        out = {
            "framework_a_name": self.skeleton.principles.framework_a_name,
            "framework_a": [asdict(p) for p in self.skeleton.principles.framework_a],
            "selection_rule": self.skeleton.principles.selection_rule,
        }
        if self.principle_mode == "extended" and self.skeleton.principles.optional_frameworks:
            out["framework_b_name"] = self.skeleton.principles.optional_frameworks.get("framework_b_name", "")
            out["framework_b"] = self.skeleton.principles.optional_frameworks.get("framework_b", [])
        return out


REQUIRED_TOP_FIELDS = {
    "template_id", "schema_version", "enabled", "domain", "diagram_type",
    "enforcement", "leakage_review", "skeleton", "extraction_guidelines", "source_meta",
}


def load_template(path: Path, *, principle_mode: str = "default") -> TemplateConfig:
    """加载 YAML 模板，返回 TemplateConfig。校验必填字段。"""
    if not path.exists():
        raise TemplateLoadError(f"template file not found: {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))

    missing = REQUIRED_TOP_FIELDS - set(raw.keys())
    if missing:
        raise TemplateLoadError(f"missing required fields: {missing}")

    lr = raw["leakage_review"]
    leakage = LeakageReview(
        status=lr["status"], reviewer=lr["reviewer"],
        reviewed_at=str(lr.get("reviewed_at", "")), source_note=lr.get("source_note", ""),
    )

    sk = raw["skeleton"]
    flex_raw = sk["layer_flexibility"]
    flex = LayerFlexibility(
        baseline_layer_count=flex_raw["baseline_layer_count"],
        allowed_range=tuple(flex_raw["allowed_range"]),
        ordering_rule=flex_raw["ordering_rule"],
        merge_rule=flex_raw["merge_rule"],
    )

    layers = (
        LayerSpec(
            name=layer_raw["name"], focus=tuple(layer_raw["focus"]),
            extraction_hint=layer_raw["extraction_hint"],
            module_categories=tuple(layer_raw["module_categories"]),
            module_examples=tuple(layer_raw.get("module_examples", [])),
            aliases=tuple(layer_raw.get("aliases", [])),
        )
        for layer_raw in sk["layers"]
    )

    pr_raw = sk["principles"]
    principles = Principles(
        framework_a_name=pr_raw["framework_a_name"],
        framework_a=tuple(PrincipleItem(**p) for p in pr_raw["framework_a"]),
        selection_rule=pr_raw["selection_rule"],
        optional_frameworks=pr_raw.get("optional_frameworks"),
    )

    skeleton = Skeleton(layer_flexibility=flex, layers=tuple(layers), principles=principles)

    logger.info("已加载模板：%s (domain=%s, diagram_type=%s)", raw["template_id"], raw["domain"], raw["diagram_type"])

    return TemplateConfig(
        template_id=raw["template_id"],
        schema_version=raw["schema_version"],
        enabled=raw["enabled"],
        domain=raw["domain"],
        diagram_type=raw["diagram_type"],
        enforcement=raw["enforcement"],
        compatibility_note=raw.get("compatibility_note", ""),
        leakage_review=leakage,
        skeleton=skeleton,
        extraction_guidelines=tuple(raw["extraction_guidelines"]),
        source_meta=raw["source_meta"],
        principle_mode=principle_mode,
    )
