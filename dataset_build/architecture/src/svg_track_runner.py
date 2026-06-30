"""SVG 轨编排（v2.7 spec §6.3）。

流程：
1. svg_renderer_registry.render(arch) → SVG
2. emit render_started → layer_completed * N → snapshot_written → render_completed
3. 写 diagram.svg
4. 返回 RenderArtifact（preview_svg_path=None）
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from pathlib import Path
from typing import Any

from event_emitter import EventEmitter
from render_artifact import RenderArtifact
from svg_renderer_registry import build_default_registry as build_svg_registry

logger = logging.getLogger(__name__)


async def run_svg_track(
    architecture: dict[str, Any],
    *,
    output_dir: Path,
    emitter: EventEmitter,
    style_config: dict[str, Any],
) -> RenderArtifact:
    """运行 SVG 轨，返回 RenderArtifact。

    C-1：渲染失败时仍写 validation.json + 返回 failed RenderArtifact，
    不允许把异常上抛到 RenderTrack 让 validation.json 缺失。
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    emitter.emit(track="svg", event_type="render_started")

    svg_text: str = ""
    track_status: str = "passed"
    hard_errors: list[dict] = []
    soft_warnings: list[dict] = []
    layers = architecture.get("layers", []) or []

    try:
        # 1. 同步渲染（SVG 字符串）—— to_thread 防阻塞 event loop
        registry = build_svg_registry()
        svg_text = await asyncio.to_thread(registry.render, architecture)

        # 2. emit 每个 layer 完成
        for idx, layer in enumerate(layers):
            emitter.emit(
                track="svg", event_type="layer_completed",
                payload={"layer_id": "l%d" % idx, "layer_name": layer.get("name", "")},
            )

        # 3. 写最终 SVG
        svg_path = output_dir / "diagram.svg"
        svg_path.write_text(svg_text, encoding="utf-8")
        emitter.emit(
            track="svg", event_type="snapshot_written",
            payload={"snapshot_ref": svg_path.name},
        )
    except Exception as exc:
        logger.warning("svg_render_failed err=%s", exc)
        track_status = "failed"
        hard_errors.append({
            "category": "renderer",
            "msg": f"svg render failed: {str(exc)[:200]}",
            "source": "svg_renderer_registry",
        })
        emitter.emit(
            track="svg", event_type="render_failed",
            payload={"reason": "renderer", "detail": str(exc)[:200]},
        )

    duration_ms = int((time.monotonic() - t0) * 1000)
    emitter.emit(
        track="svg", event_type="render_completed",
        payload={"duration_ms": duration_ms, "byte_size": len(svg_text)},
    )

    svg_validation = {
        "track": "svg",
        "status": track_status,
        "hard_errors": hard_errors,
        "soft_warnings": soft_warnings,
        "metrics": {
            "output_bytes": len(svg_text.encode("utf-8")) if svg_text else 0,
            "duration_ms": duration_ms,
        },
    }
    (output_dir / "validation.json").write_text(
        json.dumps(svg_validation, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    return RenderArtifact(
        track="svg",
        kind="svg",
        text=svg_text,
        preview_svg_path=None,
        metrics={
            "duration_ms": duration_ms,
            "byte_size": len(svg_text),
            "node_count": len(layers),
        },
        validation=svg_validation,
        events_path="events.jsonl",
    )
