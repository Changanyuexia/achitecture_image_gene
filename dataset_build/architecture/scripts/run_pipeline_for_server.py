"""dataset_build pipeline server-facing CLI wrapper（spec §9.4）。

⚠️ DEPRECATED（2026-05-21）：v2.7 spec 决定砍前端 + 冻结 `dataset_build/server/`，
本 wrapper 不再作为一期主入口。新方向见
`dataset_build/2026-05-21-pipeline-v2.7-backend-only-spec.md` §6.4 —— 一期主入口
改为 `architecture/scripts/run_pipeline_v27.py`（纯 CLI + in-process pipeline）。

本文件原地保留作为二期接前端时的参考；不要再扩展、不要再 import 调用。

P0a 阶段只支持 --mock 模式（不调真实 LLM/renderer），用于 server / 前端联调。
P0b 阶段接入真实 pipeline。

退出码：0 成功 / 1 阶段 I 失败 / 2 阶段 II 单轨失败 / 3 阶段 II 双轨失败 / 4 超时被 kill
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
SRC_DIR = SCRIPT_DIR.parent / "src"
sys.path.insert(0, str(SRC_DIR))

from template_loader import load_template, TemplateLoadError  # noqa: E402

logger = logging.getLogger(__name__)


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


class EventEmitter:
    """简易 file/null/stdout sink 抽象。spike 阶段够用。

    # TODO(P0b): 真实 pipeline 事件量大时，改为构造时 open / 析构时 close 长持句柄
    """

    def __init__(self, *, run_id: str, events_path: Path, sink: str) -> None:
        self.run_id = run_id
        self.events_path = events_path
        self.sink = sink
        self.seq = 0
        self._dir_ensured = False  # 新增：避免每次 emit 都调用 mkdir

    def emit(self, *, track: str, event_type: str, payload: dict | None = None) -> None:
        self.seq += 1
        event = {
            "run_id": self.run_id,
            "seq": self.seq,
            "timestamp": utc_now(),
            "track": track,
            "event_type": event_type,
            "payload": payload or {},
        }
        line = json.dumps(event, ensure_ascii=False)
        if self.sink == "file":
            if not self._dir_ensured:
                self.events_path.parent.mkdir(parents=True, exist_ok=True)
                self._dir_ensured = True
            with self.events_path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
        elif self.sink == "stdout":
            # stdout sink：事件流直接写 stdout（不是日志，避免使用 print）
            sys.stdout.write(line + "\n")
            sys.stdout.flush()
        # null sink → 不输出


def main() -> int:
    parser = argparse.ArgumentParser(
        description="dataset_build pipeline server-facing CLI wrapper (spec §9.4)"
    )
    parser.add_argument("--content", type=Path, required=True, help="输入 MD 文件路径")
    parser.add_argument("--template", type=Path, required=True, help="领域模板 YAML 路径")
    parser.add_argument("--style", type=Path, default=None, help="可选：样式覆盖 YAML 路径")
    parser.add_argument("--diagram-type", required=True, help="图表类型（如 总体架构图）")
    parser.add_argument("--output-dir", type=Path, required=True, help="产物输出目录")
    parser.add_argument("--run-id", required=True, help="本次运行唯一 ID")
    parser.add_argument(
        "--event-sink",
        choices=["file", "null", "stdout"],
        default="file",
        help="事件输出方式：file（写 events.jsonl）/ stdout（行式输出）/ null（静默）",
    )
    parser.add_argument(
        "--event-granularity",
        choices=["coarse", "medium", "fine"],
        default="medium",
        help="事件粒度（粗/中/细），P0b 接入后生效",
    )
    parser.add_argument(
        "--principle-mode",
        choices=["default", "extended"],
        default="default",
        help="模板原则加载模式：default（仅 framework_a）/ extended（含 framework_b）",
    )
    parser.add_argument("--mock", action="store_true", help="跳过真实 LLM/renderer，用于联调")
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="日志级别",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    events_path = args.output_dir / "events.jsonl"
    stage1_dir = args.output_dir / "stage1"
    stage1_dir.mkdir(parents=True, exist_ok=True)
    emitter = EventEmitter(run_id=args.run_id, events_path=events_path, sink=args.event_sink)

    emitter.emit(track="stage1", event_type="stage1_started")

    # 加载模板（阶段 I 首步）
    try:
        template = load_template(args.template, principle_mode=args.principle_mode)
    except TemplateLoadError as e:
        emitter.emit(
            track="*",
            event_type="pipeline_failed",
            payload={"reason": "template_load", "detail": str(e)},
        )
        logger.error("template_load_failed path=%s reason=%s", args.template, e)
        return 1

    emitter.emit(
        track="stage1",
        event_type="stage1_step_completed",
        payload={"step": "template_loaded", "template_id": template.template_id},
    )

    if not args.mock:
        # 真实模式：P0b 接入
        emitter.emit(
            track="*",
            event_type="pipeline_failed",
            payload={"reason": "not_implemented", "detail": "real pipeline pending P0b"},
        )
        logger.error("real_pipeline_not_implemented run_id=%s", args.run_id)
        return 1

    # mock 模式：直接产 fixture architecture.json
    mock_arch = {
        "title": f"mock_{args.diagram_type}",
        "diagram_type": args.diagram_type,
        "orientation": "vertical_layers",
        "layout": {
            "layer_order": [],
            "show_right_banner": False,
            "right_banner_text": "",
            "side_labels": [],
            "cross_layer_labels": [],
        },
        "layers": [
            {
                "name": layer.name,
                "sections": [
                    {
                        "title": f"{layer.name}_默认分组",
                        "description": "",
                        "section_type": "default",
                        "items": list(layer.module_examples[:3]),
                    },
                ],
            }
            for layer in template.skeleton.layers[:2]  # mock 只取前 2 层
        ],
        "design_principles": [],
    }
    (stage1_dir / "architecture.json").write_text(
        json.dumps(mock_arch, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (stage1_dir / "extraction_report.json").write_text(
        json.dumps(
            {"mock": True, "hard_errors": [], "soft_warnings": []},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    emitter.emit(track="stage1", event_type="stage1_completed", payload={"mock": True})
    emitter.emit(
        track="*",
        event_type="pipeline_completed",
        payload={"status": "passed", "mock": True},
    )
    logger.info("mock_pipeline_done run_id=%s output_dir=%s", args.run_id, args.output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
