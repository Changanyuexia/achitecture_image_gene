"""XML 轨编排（v2.7 spec §5.1 #10 / §6.3）。

流程：
1. xml_renderer_registry.render(arch) → drawio XML
2. emit render_started → layer_completed * N
3. 写 diagram.xml
4. emit snapshot_written
5. 转预览 SVG（复用 render_drawio_xml_to_svg）→ 失败也不挂主轨
6. emit render_completed
7. 写 validation.json（无论成功失败都落盘 —— C-1 修复）
8. 返回 RenderArtifact
"""
from __future__ import annotations

import asyncio
import json
import logging
import sys
import time
from pathlib import Path
from typing import Any

from event_emitter import EventEmitter
from render_artifact import RenderArtifact
from xml_renderer_registry import build_default_registry as build_xml_registry

logger = logging.getLogger(__name__)


def convert_xml_to_preview_svg(xml_text: str) -> str:
    """转 drawio XML 到 SVG（供 debug 预览用）。

    复用 architecture/scripts/render_drawio_xml_to_svg.py。
    抽函数便于 monkeypatch 测试。
    """
    scripts_dir = Path(__file__).resolve().parent.parent / "scripts"
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))
    from render_drawio_xml_to_svg import render_drawio_xml_to_svg
    return render_drawio_xml_to_svg(xml_text)


async def run_xml_track(
    architecture: dict[str, Any],
    *,
    output_dir: Path,
    emitter: EventEmitter,
    style_config: dict[str, Any],
) -> RenderArtifact:
    """运行 XML 轨，返回 RenderArtifact。

    C-1：渲染或预览失败时都要写 validation.json + 返回 failed RenderArtifact，
    不允许把异常上抛到 RenderTrack 让 validation.json 缺失。
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    emitter.emit(track="xml", event_type="render_started")

    xml_text: str = ""
    preview_rel_path: str | None = None
    track_status: str = "passed"
    hard_errors: list[dict] = []
    soft_warnings: list[dict] = []
    layers = architecture.get("layers", []) or []

    try:
        # 1. 同步渲染（XML 字符串）—— to_thread 防阻塞 event loop
        registry = build_xml_registry()
        xml_text = await asyncio.to_thread(registry.render, architecture)

        # 2. emit 每个 layer 完成
        for idx, layer in enumerate(layers):
            emitter.emit(
                track="xml", event_type="layer_completed",
                payload={"layer_id": "l%d" % idx, "layer_name": layer.get("name", "")},
            )

        # 3. 写最终 XML
        xml_path = output_dir / "diagram.xml"
        xml_path.write_text(xml_text, encoding="utf-8")
        emitter.emit(
            track="xml", event_type="snapshot_written",
            payload={"snapshot_ref": xml_path.name},
        )

        # 4. 转预览 SVG（失败不阻塞主轨 —— v2.6 决策 #10）
        try:
            svg_text = await asyncio.to_thread(convert_xml_to_preview_svg, xml_text)
            preview_svg_path = output_dir / "diagram.xml.preview.svg"
            preview_svg_path.write_text(svg_text, encoding="utf-8")
            preview_rel_path = preview_svg_path.name
            logger.info(
                "xml_preview_svg_written path=%s bytes=%d",
                preview_svg_path, len(svg_text),
            )
        except Exception as exc:
            logger.warning("xml_preview_conversion_failed err=%s", exc)
            track_status = "passed_with_preview_failure"
            soft_warnings.append({
                "category": "preview",
                "msg": f"xml→svg preview render failed: {str(exc)[:200]}",
            })
            emitter.emit(
                track="xml", event_type="render_failed",
                payload={"reason": "preview_conversion", "detail": str(exc)[:200]},
            )
    except Exception as exc:
        logger.warning("xml_render_failed err=%s", exc)
        track_status = "failed"
        hard_errors.append({
            "category": "renderer",
            "msg": f"xml render failed: {str(exc)[:200]}",
            "source": "xml_renderer_registry",
        })
        emitter.emit(
            track="xml", event_type="render_failed",
            payload={"reason": "renderer", "detail": str(exc)[:200]},
        )

    duration_ms = int((time.monotonic() - t0) * 1000)
    emitter.emit(
        track="xml", event_type="render_completed",
        payload={"duration_ms": duration_ms},
    )

    xml_validation = {
        "track": "xml",
        "status": track_status,
        "hard_errors": hard_errors,
        "soft_warnings": soft_warnings,
        "metrics": {
            "output_bytes": len(xml_text.encode("utf-8")) if xml_text else 0,
            "duration_ms": duration_ms,
        },
    }
    (output_dir / "validation.json").write_text(
        json.dumps(xml_validation, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    return RenderArtifact(
        track="xml",
        kind="drawio_xml",
        text=xml_text,
        preview_svg_path=preview_rel_path,
        metrics={"duration_ms": duration_ms, "node_count": len(layers)},
        validation=xml_validation,
        events_path="events.jsonl",
    )
