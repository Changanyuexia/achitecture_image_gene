"""Domain profile loader。

把原 architecture_pipeline.py 顶部硬编码的领域词（KNOWN_LAYER_NAMES /
SECTION_TYPE_HINTS / NOISE_ITEM_PATTERNS / PROPERTY_LIKE_ITEMS / LAYER_STYLE_MAP）
外置成 architecture/profiles/<name>.json，运行时按 env BAGUWEN_ARCH_DOMAIN_PROFILE
或显式 load_profile(name=...) 选择。

设计目标：
1. 默认 generic profile 完全不带任何业务词，保证泛化。
2. profile 文件可任意新增，不需改代码。
3. 调用方拿到的 DomainProfile 是 frozen dataclass，避免运行时被改写。
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_PROFILE_NAME = "generic"
PROFILE_ENV_VAR = "BAGUWEN_ARCH_DOMAIN_PROFILE"
PROFILES_DIR = Path(__file__).resolve().parents[1] / "profiles"


@dataclass(frozen=True)
class LayerStyle:
    border: str
    label_fill: str
    label_stroke: str
    section_fill: str
    section_stroke: str
    card_fill: str
    card_stroke: str

    def as_dict(self) -> dict[str, str]:
        return {
            "border": self.border,
            "label_fill": self.label_fill,
            "label_stroke": self.label_stroke,
            "section_fill": self.section_fill,
            "section_stroke": self.section_stroke,
            "card_fill": self.card_fill,
            "card_stroke": self.card_stroke,
        }


@dataclass(frozen=True)
class DomainProfile:
    profile_name: str
    description: str
    layer_name_hints: tuple[str, ...] = field(default_factory=tuple)
    section_type_hints: tuple[str, ...] = field(default_factory=tuple)
    noise_item_patterns: tuple[str, ...] = field(default_factory=tuple)
    property_like_items: frozenset[str] = field(default_factory=frozenset)
    layer_style_palette: tuple[LayerStyle, ...] = field(default_factory=tuple)

    def style_for_layer_index(self, index: int) -> LayerStyle:
        if not self.layer_style_palette:
            return _FALLBACK_STYLE
        return self.layer_style_palette[index % len(self.layer_style_palette)]

    def style_for_layer_name(self, name: str, index: int) -> LayerStyle:
        # profile 不再按业务名 -> 颜色硬绑（去硬编码）；统一按 index 轮换调色板。
        # 若调用方需要"同名层稳定一致的颜色"，由 renderer 自己按 name 维护一份
        # name->index 的稳定映射，不污染 profile。
        return self.style_for_layer_index(index)


_FALLBACK_STYLE = LayerStyle(
    border="#666666",
    label_fill="#eeeeee",
    label_stroke="#666666",
    section_fill="#eeeeee",
    section_stroke="#666666",
    card_fill="#f5f5f5",
    card_stroke="#666666",
)


def list_available_profiles(profiles_dir: Path | None = None) -> list[str]:
    target_dir = profiles_dir or PROFILES_DIR
    if not target_dir.exists():
        return []
    return sorted(p.stem for p in target_dir.glob("*.json"))


def load_profile(
    name: str | None = None,
    *,
    profiles_dir: Path | None = None,
) -> DomainProfile:
    target_dir = profiles_dir or PROFILES_DIR
    effective_name = (name or os.environ.get(PROFILE_ENV_VAR, "").strip() or DEFAULT_PROFILE_NAME).strip()
    profile_path = target_dir / f"{effective_name}.json"
    if not profile_path.exists():
        available = list_available_profiles(target_dir)
        raise FileNotFoundError(
            f"domain_profile_not_found name={effective_name} available={available} dir={target_dir}"
        )
    raw = json.loads(profile_path.read_text(encoding="utf-8"))
    return _parse_profile(raw, fallback_name=effective_name)


def _parse_profile(raw: dict[str, Any], *, fallback_name: str) -> DomainProfile:
    palette_raw = raw.get("layer_style_palette", []) or []
    palette: list[LayerStyle] = []
    for item in palette_raw:
        try:
            palette.append(
                LayerStyle(
                    border=str(item["border"]),
                    label_fill=str(item["label_fill"]),
                    label_stroke=str(item["label_stroke"]),
                    section_fill=str(item["section_fill"]),
                    section_stroke=str(item["section_stroke"]),
                    card_fill=str(item["card_fill"]),
                    card_stroke=str(item["card_stroke"]),
                )
            )
        except KeyError as exc:
            logger.warning("profile_palette_item_missing_field field=%s item=%s", exc, item)
            continue

    return DomainProfile(
        profile_name=str(raw.get("profile_name", fallback_name)),
        description=str(raw.get("description", "")),
        layer_name_hints=tuple(str(v) for v in raw.get("layer_name_hints", []) if str(v).strip()),
        section_type_hints=tuple(str(v) for v in raw.get("section_type_hints", []) if str(v).strip()),
        noise_item_patterns=tuple(str(v) for v in raw.get("noise_item_patterns", []) if str(v).strip()),
        property_like_items=frozenset(str(v) for v in raw.get("property_like_items", []) if str(v).strip()),
        layer_style_palette=tuple(palette),
    )
