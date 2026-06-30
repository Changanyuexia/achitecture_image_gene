"""v2.7 一期主入口：纯 CLI + in-process pipeline（v2.7 spec §3 + §6.4）。

用法：
  # 真 LLM 模式
  python3 run_pipeline_v27.py content.md \\
    --diagram-type 总体架构图 \\
    --template-id military_overall_arch_v1 \\
    --style-id 总体架构图_default_v1 \\
    --out-dir dataset_build/runs/v27_real_smoke

  # dry-run（不调 LLM）
  python3 run_pipeline_v27.py \\
    --dry-run-input path/to/architecture.json \\
    --diagram-type 总体架构图 \\
    --style-id 总体架构图_default_v1 \\
    --out-dir dataset_build/runs/v27_dry_smoke \\
    --run-name overall_dry

  # 审计模式
  python3 run_pipeline_v27.py content.md ... --audit-events

退出码：0 成功 / 1 失败
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

# sys.path 注入（脚本独立运行模式）
SCRIPT_DIR = Path(__file__).resolve().parent
SRC_DIR = SCRIPT_DIR.parent / "src"
VENDOR_DIR = SCRIPT_DIR.parents[1] / "vendor" / "python"
for d in (VENDOR_DIR, SRC_DIR, SCRIPT_DIR):
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))

from pipeline_v27_runner import PipelineConfig, run_pipeline_v27  # noqa: E402
from run_architecture_pipeline import load_env_file  # noqa: E402
from runs_gc import gc_runs  # noqa: E402

logger = logging.getLogger(__name__)

# monorepo 根（dataset_build/ 的父目录）—— .env.openrouter 默认位置
# SCRIPT_DIR = .../Baguwen_core_V2_ralph/dataset_build/architecture/scripts/
# parents[2] = .../Baguwen_core_V2_ralph/
REPO_ROOT = SCRIPT_DIR.resolve().parents[2]


def _build_argparser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="dataset_build v2.7 backend-only pipeline (content.md → 真 LLM → architecture.json → 双轨产物)",
    )
    p.add_argument("content_md", type=Path, nargs="?",
                   help="content.md 路径（dry-run 模式可省略）")
    p.add_argument("--diagram-type", required=True,
                   help="diagram_type，如 总体架构图 / 树型组成结构图 等")
    p.add_argument("--template-id", default=None,
                   help="内置 domain_template id（与 --template-file 互斥）")
    p.add_argument("--template-file", type=Path, default=None,
                   help="外部 domain_template.yaml 文件（覆盖 --template-id）")
    p.add_argument("--style-id", default=None,
                   help="内置 style id")
    p.add_argument("--style-file", type=Path, default=None,
                   help="外部 style.json 文件（覆盖 --style-id）")
    p.add_argument("--out-dir", type=Path, required=True,
                   help="runs 父目录（GC 在此目录跑）")
    p.add_argument("--run-name", default=None,
                   help="run 子目录名；缺省 = 自动生成 run_id")
    p.add_argument("--dry-run-input", type=Path, default=None,
                   help="dry-run 模式：跳过 LLM，直接从此 architecture.json 切入阶段 II")
    p.add_argument("--audit-events", action="store_true",
                   help="写 events.jsonl 审计 log（默认 NullSink 沉默）")
    p.add_argument("--no-gc", action="store_true",
                   help="跳过 runs/ 历史 GC")
    p.add_argument("--llm-model", default="qwen/qwen3.6-27b",
                   help="LLM 模型 id")
    p.add_argument("--env-file", type=Path, default=REPO_ROOT / ".env.openrouter",
                   help="OpenRouter 环境变量文件路径（默认 REPO_ROOT/.env.openrouter）")
    p.add_argument("--log-level", default="INFO",
                   choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    return p


def main(argv: list[str] | None = None) -> int:
    args = _build_argparser().parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    # 参数校验
    if args.dry_run_input is None and args.content_md is None:
        logger.error("必须传 content_md 位置参数或 --dry-run-input")
        return 1
    if args.template_id is None and args.template_file is None and args.dry_run_input is None:
        logger.warning("既无 --template-id 也无 --template-file，阶段 I 走 generic prompt")

    # 真 LLM 模式加载 .env.openrouter（dry-run 不需 LLM 凭据）
    if args.dry_run_input is None:
        if not args.env_file.exists():
            logger.error("OpenRouter 环境变量文件不存在：%s（请 cp .env.openrouter.example 后填 API key）", args.env_file)
            return 1
        load_env_file(args.env_file)
        logger.info("loaded_env_file path=%s", args.env_file)

    # GC
    args.out_dir.mkdir(parents=True, exist_ok=True)
    deleted = gc_runs(args.out_dir, no_gc=args.no_gc)
    if deleted:
        logger.info("runs_gc_done count=%d", len(deleted))

    config = PipelineConfig(
        content_md_path=args.content_md,
        diagram_type=args.diagram_type,
        template_id=args.template_id,
        template_file=args.template_file,
        style_id=args.style_id,
        style_file=args.style_file,
        out_dir=args.out_dir,
        run_name=args.run_name or "run",
        dry_run_input=args.dry_run_input,
        audit_events=args.audit_events,
        no_gc=args.no_gc,
        llm_model=args.llm_model,
    )

    try:
        result = asyncio.run(run_pipeline_v27(config))
    except Exception:
        logger.exception("run_pipeline_v27 crashed")
        return 1

    logger.info(
        "pipeline_done run_id=%s status=%s run_dir=%s",
        result.run_id, result.status, result.run_dir,
    )
    return 0 if result.status == "succeeded" else 1


if __name__ == "__main__":
    raise SystemExit(main())
