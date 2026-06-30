#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys


PROJECT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = PROJECT_DIR / "data" / "mock_stress_ir"
OUT_DIR = PROJECT_DIR / "outputs" / "safety_check" / "mock_stress"


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cases = build_cases()
    results = []
    for case in cases:
        name = case["name"]
        ir_path = DATA_DIR / f"{name}.json"
        ir_path.write_text(json.dumps(case["ir"], ensure_ascii=False, indent=2), encoding="utf-8")
        render_cmd = [
            sys.executable,
            str(PROJECT_DIR / "scripts" / "run_pipeline_v1.py"),
            "--dry-run-input",
            str(ir_path),
            "--out-dir",
            str(OUT_DIR),
            "--run-name",
            name,
            "--require-graphviz",
        ]
        render = subprocess.run(render_cmd, cwd=str(REPO_ROOT), text=True, capture_output=True)
        stage_dir = OUT_DIR / name / "stage2" / "graphviz"
        svg_path = stage_dir / "diagram.svg"
        png_path = stage_dir / "diagram.png"
        validation_json = read_json(stage_dir / "validation.json")
        render_report = read_json(stage_dir / "render_report.json")
        results.append(
            {
                "name": name,
                "diagram_type": case["ir"].get("diagram_type", ""),
                "render_returncode": render.returncode,
                "passed": render.returncode == 0 and svg_path.exists() and png_path.exists() and render_report.get("passed", False),
                "svg": str(svg_path),
                "png": str(png_path),
                "validation": validation_json,
                "render_report": render_report,
                "stderr": render.stderr[-800:],
            }
        )
    summary_path = OUT_DIR / "summary.json"
    summary_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"summary": str(summary_path), "total": len(results), "failing": [r for r in results if not r["passed"]]}, ensure_ascii=False, indent=2))
    if any(not item["passed"] for item in results):
        raise SystemExit(1)


def build_cases() -> list[dict]:
    return [
        case_linear("flow_01_linear", "系统功能逻辑流程图", 6),
        case_branch("flow_02_branch_merge", "系统功能逻辑流程图"),
        case_feedback("flow_03_algorithm_loop", "算法流程图"),
        case_state("flow_04_state_transition"),
        case_page("flow_05_page_flow"),
        case_parallel("flow_06_parallel_merge"),
        case_nested_decisions("flow_07_nested_decisions"),
        case_long_labels("flow_08_long_labels"),
        case_data_store("flow_09_data_store"),
        case_multi_feedback("flow_10_multi_feedback"),
    ]


def base_ir(name: str, diagram_type: str, title: str, nodes: list[dict], edges: list[dict]) -> dict:
    return {
        "schema_version": "typed_graph_ir/v1",
        "diagram_type": diagram_type,
        "title": title,
        "nodes": nodes,
        "edges": edges,
    }


def node(node_id: str, label: str, kind: str = "process") -> dict:
    return {"id": node_id, "label": label, "kind": kind, "evidence": label}


def edge(edge_id: str, source: str, target: str, kind: str = "control_flow", label: str = "") -> dict:
    return {"id": edge_id, "source": source, "target": target, "kind": kind, "label": label, "evidence": label or edge_id}


def case_linear(name: str, diagram_type: str, count: int) -> dict:
    nodes = [node("start", "开始", "start")]
    nodes += [node(f"n{i}", f"处理步骤{i}") for i in range(1, count + 1)]
    nodes.append(node("end", "结束", "end"))
    order = [item["id"] for item in nodes]
    edges = [edge(f"e{i}", order[i], order[i + 1]) for i in range(len(order) - 1)]
    return {"name": name, "ir": base_ir(name, diagram_type, f"Mock {name}", nodes, edges)}


def case_branch(name: str, diagram_type: str) -> dict:
    nodes = [
        node("start", "开始", "start"),
        node("import", "数据导入"),
        node("check", "格式是否正确", "decision"),
        node("fix", "修正格式"),
        node("parse", "解析任务"),
        node("merge", "汇聚校验", "merge"),
        node("end", "结束", "end"),
    ]
    edges = [
        edge("e1", "start", "import"),
        edge("e2", "import", "check"),
        edge("e3", "check", "parse", "branch", "是"),
        edge("e4", "check", "fix", "branch", "否"),
        edge("e5", "fix", "merge", "merge"),
        edge("e6", "parse", "merge", "merge"),
        edge("e7", "merge", "end"),
    ]
    return {"name": name, "ir": base_ir(name, diagram_type, f"Mock {name}", nodes, edges)}


def case_feedback(name: str, diagram_type: str) -> dict:
    nodes = [
        node("start", "开始", "start"),
        node("input", "输入样本与参数"),
        node("pre", "数据预处理"),
        node("model", "初始化模型"),
        node("metric", "计算评价指标"),
        node("judge", "满足收敛条件", "decision"),
        node("update", "更新权重参数"),
        node("output", "输出评估结果", "output"),
        node("end", "结束", "end"),
    ]
    edges = [
        edge("e1", "start", "input"),
        edge("e2", "input", "pre"),
        edge("e3", "pre", "model"),
        edge("e4", "model", "metric"),
        edge("e5", "metric", "judge"),
        edge("e6", "judge", "output", "branch", "是"),
        edge("e7", "judge", "update", "branch", "否"),
        edge("e8", "update", "metric", "feedback", "迭代"),
        edge("e9", "output", "end"),
    ]
    return {"name": name, "ir": base_ir(name, diagram_type, f"Mock {name}", nodes, edges)}


def case_state(name: str) -> dict:
    nodes = [node("idle", "空闲", "start"), node("ready", "就绪"), node("running", "运行中"), node("paused", "暂停"), node("failed", "故障"), node("done", "完成", "end")]
    edges = [
        edge("e1", "idle", "ready", label="初始化"),
        edge("e2", "ready", "running", label="启动"),
        edge("e3", "running", "paused", label="暂停"),
        edge("e4", "paused", "running", "feedback", "继续"),
        edge("e5", "running", "failed", label="异常"),
        edge("e6", "failed", "ready", "feedback", "恢复"),
        edge("e7", "running", "done", label="完成"),
    ]
    return {"name": name, "ir": base_ir(name, "状态转移图", f"Mock {name}", nodes, edges)}


def case_page(name: str) -> dict:
    nodes = [node("home", "首页", "start"), node("list", "任务列表"), node("detail", "任务详情"), node("edit", "编辑页面"), node("confirm", "提交确认", "decision"), node("success", "结果页", "end")]
    edges = [
        edge("e1", "home", "list"),
        edge("e2", "list", "detail"),
        edge("e3", "detail", "edit"),
        edge("e4", "edit", "confirm"),
        edge("e5", "confirm", "success", "branch", "确认"),
        edge("e6", "confirm", "edit", "feedback", "返回修改"),
    ]
    return {"name": name, "ir": base_ir(name, "页面流转交互图", f"Mock {name}", nodes, edges)}


def case_parallel(name: str) -> dict:
    nodes = [node("start", "开始", "start"), node("split", "任务拆分"), node("a", "文本解析"), node("b", "表格解析"), node("c", "图像识别"), node("merge", "多源融合", "merge"), node("end", "结束", "end")]
    edges = [edge("e1", "start", "split"), edge("e2", "split", "a", "branch", "文本"), edge("e3", "split", "b", "branch", "表格"), edge("e4", "split", "c", "branch", "图像"), edge("e5", "a", "merge", "merge"), edge("e6", "b", "merge", "merge"), edge("e7", "c", "merge", "merge"), edge("e8", "merge", "end")]
    return {"name": name, "ir": base_ir(name, "系统功能逻辑流程图", f"Mock {name}", nodes, edges)}


def case_nested_decisions(name: str) -> dict:
    nodes = [node("start", "开始", "start"), node("auth", "权限是否通过", "decision"), node("type", "任务类型判断", "decision"), node("manual", "人工复核"), node("auto", "自动处理"), node("reject", "拒绝并记录", "output"), node("end", "结束", "end")]
    edges = [edge("e1", "start", "auth"), edge("e2", "auth", "type", "branch", "通过"), edge("e3", "auth", "reject", "branch", "拒绝"), edge("e4", "type", "manual", "branch", "复杂"), edge("e5", "type", "auto", "branch", "简单"), edge("e6", "manual", "end"), edge("e7", "auto", "end"), edge("e8", "reject", "end")]
    return {"name": name, "ir": base_ir(name, "系统功能逻辑流程图", f"Mock {name}", nodes, edges)}


def case_long_labels(name: str) -> dict:
    nodes = [node("start", "开始", "start"), node("n1", "读取跨系统任务描述并进行字段完整性检查"), node("n2", "基于规则和模型联合生成候选执行路径"), node("n3", "输出可追溯的执行计划与异常处理建议"), node("end", "结束", "end")]
    edges = [edge("e1", "start", "n1"), edge("e2", "n1", "n2", label="字段完整"), edge("e3", "n2", "n3", label="候选路径收敛"), edge("e4", "n3", "end")]
    return {"name": name, "ir": base_ir(name, "算法流程图", f"Mock {name}", nodes, edges)}


def case_data_store(name: str) -> dict:
    nodes = [node("start", "开始", "start"), node("extract", "抽取数据"), node("store", "知识库", "data_store"), node("query", "检索匹配"), node("end", "结束", "end")]
    edges = [edge("e1", "start", "extract"), edge("e2", "extract", "store", "data_flow"), edge("e3", "store", "query", "data_flow"), edge("e4", "query", "end")]
    return {"name": name, "ir": base_ir(name, "系统功能逻辑流程图", f"Mock {name}", nodes, edges)}


def case_multi_feedback(name: str) -> dict:
    nodes = [node("start", "开始", "start"), node("plan", "生成方案"), node("sim", "仿真验证"), node("review", "专家评审", "decision"), node("fix", "修订方案"), node("publish", "发布结果"), node("end", "结束", "end")]
    edges = [edge("e1", "start", "plan"), edge("e2", "plan", "sim"), edge("e3", "sim", "review"), edge("e4", "review", "publish", "branch", "通过"), edge("e5", "review", "fix", "branch", "不通过"), edge("e6", "fix", "plan", "feedback", "重新规划"), edge("e7", "sim", "fix", "feedback", "指标异常"), edge("e8", "publish", "end")]
    return {"name": name, "ir": base_ir(name, "算法流程图", f"Mock {name}", nodes, edges)}


def read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
