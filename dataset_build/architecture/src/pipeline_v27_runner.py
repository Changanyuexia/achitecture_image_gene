"""pipeline_v27_runner 编排器（v2.7 spec §3 + §6.4）。

串阶段 I（LLM + validation）+ 阶段 II（双轨）；in-process 调用；
单独抽出便于测试。

注意：B2 是最小版骨架，不接入完整的
extraction_prompt_v2 / validation_tiers / repair_gate / leakage_validator 链路。
后续 task 如需补全再拆独立 task。
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
import secrets
import shutil
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# ---- 路径注入 ------------------------------------------------
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from event_emitter import EventEmitter
from event_sink import FileSink, NullSink
from openrouter_client import chat_completion, extract_text_content
from render_track import RenderTrack
from render_artifact import RenderArtifact
from svg_track_runner import run_svg_track
from xml_track_runner import run_xml_track
from template_loader import load_template, TemplateConfig
from extraction_prompt_v2 import build_extraction_prompt_v2
from architecture_normalizer import normalize as architecture_normalize
from architecture_schema_validator import validate_architecture
from validation_tiers import classify_validation_results
from repair_gate import RepairGate
from repair_prompt_v2 import build_repair_prompt_v2
from leakage_audit import run_leakage_audit
from layout_regularizer import normalize_items_for_layout
from overall_layered_renderer import _balanced_choose_card_layout

logger = logging.getLogger(__name__)

LAYOUT_GAP_MIN_ITEMS = 8
LAYOUT_GAP_SECTION_WIDTH = 964
LAYOUT_GAP_MAX_ROUNDS = 3


# ================================================================
# 配置 & 结果数据类
# ================================================================

@dataclass(frozen=True)
class PipelineConfig:
    content_md_path: Path | None
    diagram_type: str
    template_id: str | None
    template_file: Path | None
    style_id: str | None
    style_file: Path | None
    out_dir: Path
    run_name: str
    dry_run_input: Path | None  # 已有 architecture.json 时跳过 LLM
    audit_events: bool
    no_gc: bool
    llm_model: str = "qwen/qwen3.6-27b"


@dataclass
class PipelineResult:
    run_id: str
    status: str  # succeeded / failed
    run_dir: Path
    metadata: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


# ================================================================
# 工具函数
# ================================================================

def _generate_run_id(prefix: str = "r") -> str:
    """run_id 格式：r_YYYYMMDD_<6 hex>"""
    today = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d")
    suffix = secrets.token_hex(3)
    return f"{prefix}_{today}_{suffix}"


def _initial_metadata(
    run_id: str,
    config: PipelineConfig,
) -> dict[str, Any]:
    return {
        "run_id": run_id,
        "schema_version": "2.7",
        "status": "running",
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "finished_at": None,
        "inputs_meta": {
            "content_filename": (
                config.content_md_path.name if config.content_md_path else None
            ),
            "template_id": config.template_id,
            "template_checksum": None,
            "style_id": config.style_id,
            "principle_mode": "default",
        },
        "artifacts": {
            "architecture": "stage1/architecture.json",
            "extraction_report": "stage1/extraction_report.json",
            "xml": "stage2/xml/diagram.xml",
            "xml_preview_svg": None,
            "svg": "stage2/svg/diagram.svg",
        },
        "stage1_degraded": False,
        "metrics": {
            "stage1_duration_ms": 0,
            "stage2_duration_ms": 0,
            "llm_prompt_tokens": 0,
            "llm_completion_tokens": 0,
            "repair_rounds_used": 0,
        },
        "errors": [],
    }


# ================================================================
# 阶段 I：LLM 抽取 / dry-run 两条路径
# ================================================================

def _resolve_template_path(config: PipelineConfig) -> Path:
    """按优先级解析 template 文件路径：template_file > template_id。

    template_id 解析规则（与 architecture/domain_templates/ 目录约定）：
      yaml 位置 = architecture/domain_templates/<domain>/<diagram_type>.yaml
      yaml 内部含 template_id 字段（如 "military_overall_arch_v1"）
      查找方式：递归扫 domain_templates 下所有 yaml，匹配 template_id 字段

    实际存在的 yaml（截至 2026-05-21）：
      dataset_build/architecture/domain_templates/military/总体架构图.yaml
        (template_id=military_overall_arch_v1)

    dry-run 路径不需要 template（_run_stage1_via_dry_run 不调本函数）。
    """
    if config.template_file is not None:
        return config.template_file
    if config.template_id is None:
        raise ValueError("template_file 或 template_id 必须传一个")
    import yaml
    repo_root = Path(__file__).resolve().parents[3]
    templates_root = repo_root / "dataset_build" / "architecture" / "domain_templates"
    for yaml_path in templates_root.rglob("*.yaml"):
        try:
            data = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(data, dict) and data.get("template_id") == config.template_id:
            return yaml_path
    raise FileNotFoundError(f"template_id 找不到对应 yaml: {config.template_id}")


async def _run_stage1_via_llm(
    config: PipelineConfig,
    run_dir: Path,
    emitter: EventEmitter,
) -> tuple[dict[str, Any], dict[str, int]]:
    """阶段 I：跑真 LLM 抽取 architecture.json。

    chat_completion 签名为全关键字参数：
        chat_completion(*, model, messages, ...)
    返回 OpenRouter 风格 dict；用 extract_text_content() 拿文本。
    """
    emitter.emit(track="stage1", event_type="stage1_started")

    if config.content_md_path is None:
        raise ValueError(
            "_run_stage1_via_llm 要求 content_md_path 非空；"
            "dry_run_input 路径应走 _run_stage1_via_dry_run"
        )
    if not config.content_md_path.exists():
        raise FileNotFoundError(f"content_md not found: {config.content_md_path}")
    content_text = config.content_md_path.read_text(encoding="utf-8")

    # 加载 template（必须传 template_id 或 template_file）
    template_path = _resolve_template_path(config)
    template = load_template(template_path, principle_mode="default")

    # 用 extraction_prompt_v2 构造 prompt
    prompt = build_extraction_prompt_v2(
        markdown_text=content_text,
        template=template,
        diagram_type_hint=config.diagram_type,
    )

    (run_dir / "stage1").mkdir(parents=True, exist_ok=True)
    (run_dir / "stage1" / "extraction_prompt.txt").write_text(prompt, encoding="utf-8")

    messages = [{"role": "user", "content": prompt}]

    # chat_completion 全关键字参数，返回 dict（OpenRouter 格式）
    response = chat_completion(model=config.llm_model, messages=messages)

    # 提取文本内容
    text = extract_text_content(response)

    # 提取 token 用量（OpenRouter usage 字段）
    usage = response.get("usage") or {}
    token_metrics: dict[str, int] = {
        "llm_prompt_tokens": int(usage.get("prompt_tokens", 0) or 0),
        "llm_completion_tokens": int(usage.get("completion_tokens", 0) or 0),
    }

    (run_dir / "stage1" / "raw_response.json").write_text(
        json.dumps({"raw": text, **token_metrics}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    try:
        raw_arch = json.loads(_strip_code_fence(text))
    except json.JSONDecodeError as exc:
        emitter.emit(
            track="stage1", event_type="validation_failed",
            payload={"category": "json_parse", "detail": str(exc)[:200]},
        )
        raise

    pipeline_result = await _run_stage1_pipeline(
        raw_architecture=raw_arch,
        template=template,
        content_text=content_text,
        config=config,
        emitter=emitter,
        llm_model=config.llm_model,
    )

    # 合并 token metrics
    combined_tokens = {
        "llm_prompt_tokens": token_metrics["llm_prompt_tokens"]
        + pipeline_result["extra_token_metrics"]["llm_prompt_tokens"],
        "llm_completion_tokens": token_metrics["llm_completion_tokens"]
        + pipeline_result["extra_token_metrics"]["llm_completion_tokens"],
    }

    emitter.emit(track="stage1", event_type="stage1_completed")
    return pipeline_result, combined_tokens


def _strip_code_fence(text: str) -> str:
    """剥离 LLM 返回里包裹的 markdown 代码块（```json ... ``` 或 ``` ... ```）。

    LLM 经常用 ```json ... ``` 包 JSON 答案；json.loads 不识。
    P0c 骨架版用此 helper 兜底；P1 接入 parse_retry / extraction_prompt_v2 后可移除。
    """
    s = text.strip()
    if s.startswith("```"):
        first_nl = s.find("\n")
        if first_nl >= 0:
            s = s[first_nl + 1:]
        if s.rstrip().endswith("```"):
            s = s.rstrip()[:-3].rstrip()
    return s


def _detect_layout_gap_sections(architecture: dict[str, Any]) -> list[dict[str, Any]]:
    gaps: list[dict[str, Any]] = []
    for layer in architecture.get("layers", []) or []:
        layer_name = str(layer.get("name", ""))
        for section in layer.get("sections", []) or []:
            items = section.get("items", []) or []
            if not isinstance(items, list) or len(items) < LAYOUT_GAP_MIN_ITEMS:
                continue
            columns, _card_height = _balanced_choose_card_layout([str(item) for item in items], LAYOUT_GAP_SECTION_WIDTH)
            remainder = len(items) % columns
            missing = 0 if remainder == 0 else columns - remainder
            if missing <= 0:
                continue
            gaps.append({
                "layer": layer_name,
                "section": str(section.get("title", "")),
                "missing": missing,
                "columns": columns,
                "current_items": [str(item) for item in items],
                "section_ref": section,
            })
    return gaps


def _build_layout_gap_supplement_prompt(
    *,
    markdown_text: str,
    layer_name: str,
    section_title: str,
    current_items: list[str],
    missing_count: int,
) -> str:
    return (
        "你是架构图 JSON 的定点补充器。只补充指定 section 的 items，禁止重写 JSON。\n\n"
        "## 输出格式\n"
        f"只输出一个 JSON 对象：{{\"items\":[\"补充项1\", \"补充项2\"]}}。\n"
        f"`items` 必须恰好 {missing_count} 个；每项是短标签，≤30字；不得与当前已有 items 重复。\n"
        "优先从原文明确列举内容补充；如果原文使用“等智能体 / 等模块 / 等功能组件”这类开放枚举，"
        "允许按当前 section 的命名风格补齐同类短标签。"
        "如果既没有明确列举，也没有开放枚举语义，输出 {\"items\":[]}。\n\n"
        "## 目标位置\n"
        f"layer: {layer_name}\n"
        f"section: {section_title}\n"
        f"当前已有 items: {json.dumps(current_items, ensure_ascii=False)}\n"
        f"需要补充数量: {missing_count}\n\n"
        "## 输入文档\n"
        f"{markdown_text}\n"
    )


def _valid_supplement_items(raw_items: Any, current_items: list[str], expected_count: int) -> list[str]:
    if not isinstance(raw_items, list):
        return []
    current_set = set(current_items)
    result: list[str] = []
    for item in raw_items:
        text = str(item).strip()
        if not text or len(text) > 30 or text in current_set or text in result:
            continue
        result.append(text)
        if len(result) == expected_count:
            break
    return result if len(result) == expected_count else []


async def _run_stage1_via_dry_run(
    config: PipelineConfig,
    run_dir: Path,
    emitter: EventEmitter,
) -> tuple[dict, dict[str, int]]:
    """阶段 I：从 dry_run_input fixture 直接读 architecture.json，跳过 LLM"""
    emitter.emit(track="stage1", event_type="stage1_started")
    arch = json.loads(config.dry_run_input.read_text(encoding="utf-8"))
    (run_dir / "stage1").mkdir(parents=True, exist_ok=True)

    pipeline_result = await _run_stage1_pipeline(
        raw_architecture=arch,
        template=None,
        content_text=None,
        config=config,
        emitter=emitter,
        llm_model=config.llm_model,
    )

    emitter.emit(track="stage1", event_type="stage1_completed")
    return pipeline_result, {"llm_prompt_tokens": 0, "llm_completion_tokens": 0}


async def _run_stage1_pipeline(
    raw_architecture: dict,
    template: TemplateConfig | None,
    content_text: str | None,
    config: PipelineConfig,
    emitter: EventEmitter,
    llm_model: str,
) -> dict:
    """阶段 I 完整流水：normalize + validate + classify + (optional repair) + leakage audit。

    返回 dict：
      {
        "architecture": dict,                  # 最终 normalized architecture
        "normalize_actions": list[dict],
        "validation": {"status": str, "hard_errors": list, "soft_warnings": list},
        "leakage_hits": list[dict],
        "repair_round_log": list[dict],
        "stage1_degraded": bool,
        "repair_rounds_used": int,
        "extra_token_metrics": {"llm_prompt_tokens": int, "llm_completion_tokens": int},
      }
    """
    # ---- normalize + schema + classify ----
    normalized, normalize_actions = architecture_normalize(raw_architecture)
    raw_results = validate_architecture(normalized)
    classified = classify_validation_results(raw_results)

    # ---- repair 闭环（max_rounds=1，hard_errors > 0 时触发；dry-run 路径无 template 时跳过） ----
    repair_round_log: list[dict] = []
    extra_tokens = {"llm_prompt_tokens": 0, "llm_completion_tokens": 0}

    can_repair = template is not None and content_text is not None
    if can_repair and len(classified["hard_errors"]) > 0:
        gate = RepairGate(max_rounds=1)
        while gate.round_index < gate.max_rounds and len(classified["hard_errors"]) > 0:
            repair_prompt = build_repair_prompt_v2(
                markdown_text=content_text,
                current_json=normalized,
                hard_errors=classified["hard_errors"],
                template=template,
            )
            response2 = chat_completion(
                model=llm_model,
                messages=[{"role": "user", "content": repair_prompt}],
            )
            text2 = extract_text_content(response2)
            usage2 = response2.get("usage") or {}
            extra_tokens["llm_prompt_tokens"] += int(usage2.get("prompt_tokens", 0) or 0)
            extra_tokens["llm_completion_tokens"] += int(usage2.get("completion_tokens", 0) or 0)
            try:
                candidate_raw = json.loads(_strip_code_fence(text2))
            except json.JSONDecodeError as exc:
                repair_round_log.append({
                    "round": gate.round_index + 1,
                    "decision": "reject",
                    "reason": "parse_failed",
                    "detail": str(exc)[:200],
                })
                break
            candidate_normalized, more_actions = architecture_normalize(candidate_raw)
            cand_raw_results = validate_architecture(candidate_normalized)
            cand_classified = classify_validation_results(cand_raw_results)
            decision = gate.evaluate(classified, cand_classified)
            repair_round_log.append({
                "round": gate.round_index,
                "prev_hard": len(classified["hard_errors"]),
                "cand_hard": len(cand_classified["hard_errors"]),
                "decision": "accept" if decision.accept else "reject",
                "reason": decision.reason,
            })
            if decision.accept:
                normalized = candidate_normalized
                normalize_actions.extend(more_actions)
                classified = cand_classified
            if decision.stop:
                break
        repair_rounds_used = gate.round_index
    else:
        repair_rounds_used = 0

    _inject_template_default_principles(
        normalized,
        template=template,
        normalize_actions=normalize_actions,
    )

    layout_report: dict[str, Any] = {}
    normalized = normalize_items_for_layout(
        normalized,
        prefer_even=True,
        alignment_strategy="mode",
        report=layout_report,
    )

    layout_gap_supplements: list[dict[str, Any]] = []
    if content_text:
        for gap in _detect_layout_gap_sections(normalized)[:LAYOUT_GAP_MAX_ROUNDS]:
            prompt = _build_layout_gap_supplement_prompt(
                markdown_text=content_text,
                layer_name=gap["layer"],
                section_title=gap["section"],
                current_items=gap["current_items"],
                missing_count=gap["missing"],
            )
            response = chat_completion(
                model=llm_model,
                messages=[{"role": "user", "content": prompt}],
            )
            text = extract_text_content(response)
            usage = response.get("usage") or {}
            extra_tokens["llm_prompt_tokens"] += int(usage.get("prompt_tokens", 0) or 0)
            extra_tokens["llm_completion_tokens"] += int(usage.get("completion_tokens", 0) or 0)
            try:
                supplement_raw = json.loads(_strip_code_fence(text))
            except json.JSONDecodeError:
                layout_gap_supplements.append({
                    "layer": gap["layer"],
                    "section": gap["section"],
                    "requested": gap["missing"],
                    "added": [],
                    "status": "parse_failed",
                })
                continue
            added = _valid_supplement_items(
                supplement_raw.get("items") if isinstance(supplement_raw, dict) else None,
                gap["current_items"],
                gap["missing"],
            )
            if added:
                gap["section_ref"]["items"].extend(added)
            layout_gap_supplements.append({
                "layer": gap["layer"],
                "section": gap["section"],
                "requested": gap["missing"],
                "added": added,
            })

    leakage_hits = run_leakage_audit(normalized)

    stage1_degraded = len(classified["hard_errors"]) > 0
    final_validation = {
        "status": "degraded" if stage1_degraded else "passed",
        "hard_errors": classified["hard_errors"],
        "soft_warnings": classified["soft_warnings"],
    }

    return {
        "architecture": normalized,
        "normalize_actions": normalize_actions,
        "validation": final_validation,
        "leakage_hits": leakage_hits,
        "layout_actions": layout_report.get("actions", []),
        "layout_warnings": layout_report.get("warnings", []),
        "layout_gap_supplements": layout_gap_supplements,
        "repair_round_log": repair_round_log,
        "stage1_degraded": stage1_degraded,
        "repair_rounds_used": repair_rounds_used,
        "extra_token_metrics": extra_tokens,
    }


def _inject_template_default_principles(
    architecture: dict[str, Any],
    *,
    template: TemplateConfig | None,
    normalize_actions: list[dict],
) -> None:
    """总体架构图未抽到原则时，用当前模板 framework_a 显式兜底。"""
    if template is None:
        return
    if architecture.get("diagram_type") != "总体架构图":
        return
    layout = architecture.get("layout")
    if not isinstance(layout, dict):
        return
    if architecture.get("design_principles") or layout.get("cross_layer_labels"):
        return
    framework_a = list(template.skeleton.principles.framework_a)
    labels = [str(item.name).strip() for item in framework_a if str(item.name).strip()]
    if not labels:
        return
    architecture["design_principles"] = [
        {
            "name": item.name,
            "definition": item.definition,
            "manifestation": item.manifestation,
        }
        for item in framework_a
        if str(item.name).strip()
    ]
    layout["cross_layer_labels"] = labels
    layout["show_right_banner"] = True
    if not layout.get("right_banner_text"):
        layout["right_banner_text"] = "、".join(labels)
    normalize_actions.append({
        "action": "inject_template_default_principles",
        "location": "layout.cross_layer_labels",
        "labels": labels,
        "template_id": template.template_id,
    })


# ================================================================
# 主编排函数
# ================================================================

async def run_pipeline_v27(config: PipelineConfig) -> PipelineResult:
    """v2.7 主编排：阶段 I + 阶段 II（双轨）。

    产物落 config.out_dir / config.run_name / 下：
      stage1/architecture.json
      stage1/extraction_report.json
      stage2/xml/diagram.xml
      stage2/svg/diagram.svg
      metadata.json
      events.jsonl（仅 audit_events=True 时）
    """
    run_id = _generate_run_id()
    run_dir = config.out_dir / config.run_name
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "inputs").mkdir(exist_ok=True)
    (run_dir / "stage1").mkdir(exist_ok=True)
    (run_dir / "stage2" / "xml").mkdir(parents=True, exist_ok=True)
    (run_dir / "stage2" / "svg").mkdir(parents=True, exist_ok=True)

    metadata = _initial_metadata(run_id, config)

    # 建 sink / emitter
    if config.audit_events:
        sink = FileSink(run_dir / "events.jsonl")
    else:
        sink = NullSink()
    emitter = EventEmitter(run_id=run_id, sink=sink)

    # 复制输入文件（可选）
    if config.content_md_path and config.content_md_path.exists():
        shutil.copy(config.content_md_path, run_dir / "inputs" / "content.md")

    try:
        # ---- 阶段 I ----
        t0 = time.monotonic()
        if config.dry_run_input is not None:
            stage1_result, token_metrics = await _run_stage1_via_dry_run(config, run_dir, emitter)
        else:
            stage1_result, token_metrics = await _run_stage1_via_llm(config, run_dir, emitter)

        arch = stage1_result["architecture"]
        # 写 architecture.json（最终 normalized）
        (run_dir / "stage1" / "architecture.json").write_text(
            json.dumps(arch, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        # 写 extraction_report.json（完整字段契约）
        (run_dir / "stage1" / "extraction_report.json").write_text(
            json.dumps({
                "validation": stage1_result["validation"],
                "normalize_actions": stage1_result["normalize_actions"],
                "layout_actions": stage1_result["layout_actions"],
                "layout_warnings": stage1_result["layout_warnings"],
                "layout_gap_supplements": stage1_result["layout_gap_supplements"],
                "leakage_hits": stage1_result["leakage_hits"],
                "repair_round_log": stage1_result["repair_round_log"],
            }, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        # 更新 metadata
        metadata["stage1_degraded"] = stage1_result["stage1_degraded"]
        metadata["metrics"]["repair_rounds_used"] = stage1_result["repair_rounds_used"]

        metadata["metrics"]["stage1_duration_ms"] = int((time.monotonic() - t0) * 1000)
        metadata["metrics"].update(token_metrics)

        # ---- 阶段 II（双轨）----
        t1 = time.monotonic()
        xml_dir = run_dir / "stage2" / "xml"
        svg_dir = run_dir / "stage2" / "svg"

        async def _xml(arch_: dict, style_: dict) -> RenderArtifact:
            return await run_xml_track(
                arch_, output_dir=xml_dir, emitter=emitter, style_config=style_,
            )

        async def _svg(arch_: dict, style_: dict) -> RenderArtifact:
            return await run_svg_track(
                arch_, output_dir=svg_dir, emitter=emitter, style_config=style_,
            )

        track = RenderTrack(xml_renderer=_xml, svg_renderer=_svg)
        artifacts: list[RenderArtifact] = await track.run(arch, style_config={})

        metadata["metrics"]["stage2_duration_ms"] = int((time.monotonic() - t1) * 1000)

        # 更新 artifacts 路径（xml_preview_svg 若有）
        xml_artifact = next((a for a in artifacts if a.track == "xml"), None)
        if xml_artifact and xml_artifact.preview_svg_path:
            metadata["artifacts"]["xml_preview_svg"] = (
                "stage2/xml/" + xml_artifact.preview_svg_path
            )

        # 判断整体状态
        all_failed = all(
            a.validation.get("status") == "failed" for a in artifacts
        )
        if all_failed:
            metadata["status"] = "failed"
            metadata["errors"].append({"category": "render_all_failed"})
        else:
            metadata["status"] = "succeeded"

        emitter.emit(
            track="pipeline",
            event_type=(
                "pipeline_completed"
                if metadata["status"] == "succeeded"
                else "pipeline_failed"
            ),
        )

    except Exception as exc:
        logger.exception("pipeline_v27_failed run_id=%s", run_id)
        metadata["status"] = "failed"
        metadata["errors"].append({"category": "runtime", "msg": str(exc)})
        emitter.emit(
            track="pipeline",
            event_type="pipeline_failed",
            payload={"detail": str(exc)[:200]},
        )

    # ---- 写 metadata.json ----
    metadata["finished_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    (run_dir / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    return PipelineResult(
        run_id=run_id,
        status=metadata["status"],
        run_dir=run_dir,
        metadata=metadata,
    )
