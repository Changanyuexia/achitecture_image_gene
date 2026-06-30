#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
RENDERER = ROOT / "scripts" / "render_architecture_flowchart_template.py"
VALIDATOR = ROOT / "scripts" / "validate_svg_geometry.py"
RUN_ID = "safety_check"
OUT_ROOT = ROOT / "outputs" / RUN_ID
DATA_ROOT = ROOT / "data" / "mock_stress_ir_v2"


def main() -> None:
    DATA_ROOT.mkdir(parents=True, exist_ok=True)
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    summary = []
    for case_id, ir in build_cases().items():
        category = str(ir.pop("_stress_category", "misc"))
        ir_path = DATA_ROOT / f"{case_id}.json"
        ir_path.write_text(json.dumps(ir, ensure_ascii=False, indent=2), encoding="utf-8")
        run_name = f"{RUN_ID}/{case_id}"
        completed = subprocess.run(
            [sys.executable, str(RENDERER), str(ir_path), "--out-dir", str(ROOT / "outputs"), "--run-name", run_name],
            check=True,
            capture_output=True,
            text=True,
        )
        render_result = json.loads(completed.stdout)
        svg_path = Path(render_result["svg"])
        if not svg_path.is_absolute():
            svg_path = Path.cwd() / svg_path
        check_path = svg_path.parent / "geometry_check.json"
        validation = subprocess.run(
            [sys.executable, str(VALIDATOR), str(svg_path), "--out", str(check_path)],
            check=False,
            capture_output=True,
            text=True,
        )
        check = json.loads(check_path.read_text(encoding="utf-8"))
        severe_codes = {
            "edge_runs_under_node",
            "edge_touches_node_border",
            "edge_overlaps_container_border",
            "overlapping_edge_segment",
            "edge_crossing",
            "edge_runs_through_label",
            "duplicate_polyline",
            "port_congestion",
            "long_detour",
            "too_many_bends",
            "non_orthogonal_segment",
        }
        severe = [item for item in check.get("warnings", []) if item.get("code") in severe_codes]
        errors = check.get("errors", [])
        render_report = render_result.get("render_report", {})
        summary.append({
            "case": case_id,
            "category": category,
            "png": render_result.get("png", ""),
            "raw_edges": render_report.get("raw_edge_count"),
            "rendered_edges": render_report.get("node_pair_merged_edge_count"),
            "bidirectional_edges": render_report.get("bidirectional_edge_count"),
            "validator_exit": validation.returncode,
            "errors": len(errors),
            "error_codes": sorted({item.get("code") for item in errors}),
            "warnings": len(check.get("warnings", [])),
            "severe": len(severe),
            "severe_codes": sorted({item.get("code") for item in severe}),
        })
    summary_path = OUT_ROOT / "summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    sheets = write_contact_sheets(summary)
    print(json.dumps({"summary": str(summary_path), "sheets": sheets, "cases": summary}, ensure_ascii=False, indent=2))


def build_cases() -> dict[str, dict]:
    cases: dict[str, dict] = {}
    swimlane_seeds = [
        dense_loop_controls(),
        cross_module_bridge_stress(),
        fanout_fanin_diamond(),
        duplicate_bidirectional_swimlane(),
    ]
    dfd_seeds = [data_flow_resources(), bottom_resource_star_dfd()]
    compound_seeds = [compound_group_loop(), compound_duplicate_edge_stress()]
    for index in range(1, 11):
        ir = swimlane_seeds[index - 1] if index <= len(swimlane_seeds) else generated_swimlane_case(index)
        ir["_stress_category"] = "swimlane"
        cases[f"swimlane_{index:02d}_{slug(ir['title'])}"] = ir
    for index in range(1, 11):
        ir = dfd_seeds[index - 1] if index <= len(dfd_seeds) else generated_dfd_case(index)
        ir["_stress_category"] = "dfd"
        cases[f"dfd_{index:02d}_{slug(ir['title'])}"] = ir
    for index in range(1, 11):
        ir = compound_seeds[index - 1] if index <= len(compound_seeds) else generated_compound_case(index)
        ir["_stress_category"] = "compound"
        cases[f"compound_{index:02d}_{slug(ir['title'])}"] = ir
    return cases


def slug(value: str) -> str:
    mapping = {
        "密集循环控制泳道图": "dense_loop",
        "跨模块桥接压力图": "cross_bridge",
        "Fan-out Fan-in 菱形图": "fanout_fanin",
        "重复双向关系泳道图": "duplicate_bidirectional",
        "数据流程DFD压力图": "dfd_resource",
        "底部资源星型数据流": "bottom_resource_star",
        "Compound Group 闭环图": "compound_loop",
        "Compound 重复边压力图": "compound_duplicate",
    }
    for key, replacement in mapping.items():
        if key in value:
            return replacement
    return "case"


def lane(id_: str, label: str, color: str) -> dict:
    return {"id": id_, "label": label, "kind": "swimlane", "color": color}


def node(id_: str, label: str, kind: str, container: str) -> dict:
    return {"id": id_, "label": label, "kind": kind, "container": container}


def edge(source: str, target: str, kind: str = "flow", label: str = "", evidence: str = "") -> dict:
    item = {"source": source, "target": target, "kind": kind, "label": label}
    if evidence:
        item["evidence"] = evidence
    return item


def base_ir(title: str, containers: list[dict], nodes: list[dict], edges: list[dict], **extra: object) -> dict:
    ir = {
        "schema_version": "architecture_flowchart_ir/v1",
        "diagram_type": "架构流程图",
        "title": title,
        "containers": containers,
        "nodes": nodes,
        "edges": edges,
    }
    ir.update(extra)
    return ir


def dense_loop_controls() -> dict:
    containers = [
        lane("planning", "规划模型库", "blue"),
        lane("control", "实验控制", "green"),
        lane("analysis", "分析评估", "orange"),
        {"id": "bus", "label": "Kafka 消息总线", "kind": "bus", "color": "dark"},
    ]
    nodes = [
        node("p1", "模型导入", "process", "planning"),
        node("p2", "格式校验", "process", "planning"),
        node("p3", "发布部署", "process", "planning"),
        node("p4", "AI 助手", "component", "planning"),
        node("c1", "创建实验", "process", "control"),
        node("c2", "资源配置", "process", "control"),
        node("c3", "实验启动", "process", "control"),
        node("c4", "自检/加载", "process", "control"),
        node("c5", "态势更新", "process", "control"),
        node("c6", "推演引擎核心", "process", "control"),
        node("c7", "数据采集", "process", "control"),
        node("c8", "暂停/继续", "control", "control"),
        node("c9", "倍速/跳转", "control", "control"),
        node("c10", "人工干预", "control", "control"),
        node("c11", "终止归档", "process", "control"),
        node("c12", "运行态势数据流", "output", "control"),
        node("a1", "评估任务", "process", "analysis"),
        node("a2", "指标映射", "data_store", "analysis"),
        node("a3", "报告生成", "process", "analysis"),
        node("a4", "优化反馈", "output", "analysis"),
        node("bus", "Kafka 消息总线", "bus", "bus"),
    ]
    edges = [
        edge("p1", "p2"), edge("p2", "p3"), edge("p3", "p4"),
        edge("p4", "p3", "flow", evidence="双向协作"),
        edge("p3", "c1", "cross_container"), edge("c6", "p4", "cross_container"),
        edge("c1", "c2"), edge("c2", "c3"), edge("c3", "c4"), edge("c4", "c7"),
        edge("c5", "c6", "loop"), edge("c6", "c7", "loop"), edge("c7", "c5", "loop"),
        edge("c8", "c6", "control"), edge("c9", "c6", "control"), edge("c10", "c6", "control"),
        edge("c7", "c11"), edge("c11", "c12"), edge("c12", "a1", "cross_container"),
        edge("c12", "bus", "cross_container"), edge("a1", "a2"), edge("a2", "a3"), edge("a3", "a4"),
        edge("a4", "p4", "feedback"),
    ]
    return base_ir("Mock 01 密集循环控制泳道图", containers, nodes, edges)


def cross_module_bridge_stress() -> dict:
    containers = [lane("l1", "用户层", "blue"), lane("l2", "编排层", "green"), lane("l3", "执行层", "orange"), lane("l4", "监控层", "purple")]
    nodes = []
    for lane_id, prefix in [("l1", "u"), ("l2", "o"), ("l3", "e"), ("l4", "m")]:
        for index in range(1, 7):
            nodes.append(node(f"{prefix}{index}", f"{prefix.upper()}-{index}", "process", lane_id))
    edges = []
    for prefix in ["u", "o", "e", "m"]:
        edges.extend(edge(f"{prefix}{i}", f"{prefix}{i+1}") for i in range(1, 6))
    edges.extend([
        edge("u2", "o2", "cross_container"),
        edge("o3", "u3", "cross_container"),
        edge("u4", "o5", "cross_container"),
        edge("o5", "u4", "cross_container"),
        edge("o2", "e2", "cross_container"),
        edge("o4", "e5", "cross_container"),
        edge("e5", "o4", "cross_container"),
        edge("e3", "m2", "cross_container"),
        edge("m4", "e4", "cross_container"),
        edge("m6", "u1", "feedback"),
    ])
    return base_ir("Mock 02 跨模块桥接压力图", containers, nodes, edges)


def fanout_fanin_diamond() -> dict:
    containers = [lane("source", "任务入口", "blue"), lane("service", "服务编排", "green"), lane("sink", "结果汇聚", "orange")]
    nodes = [
        node("s1", "任务请求", "process", "source"),
        node("s2", "策略选择", "process", "source"),
        node("a", "分发中心", "process", "service"),
        node("b1", "校验服务", "process", "service"),
        node("b2", "资源服务", "process", "service"),
        node("b3", "推理服务", "process", "service"),
        node("b4", "审计服务", "process", "service"),
        node("c", "汇聚归一", "process", "service"),
        node("d1", "报告", "output", "sink"),
        node("d2", "告警", "output", "sink"),
    ]
    edges = [
        edge("s1", "s2"), edge("s2", "a", "cross_container"),
        edge("a", "b1"), edge("a", "b2"), edge("a", "b3"), edge("a", "b4"),
        edge("b1", "c"), edge("b2", "c"), edge("b3", "c"), edge("b4", "c"),
        edge("b3", "a", "flow", evidence="双向同步"),
        edge("c", "d1", "cross_container"), edge("c", "d2", "cross_container"),
        edge("d2", "s1", "feedback"),
    ]
    return base_ir("Mock 03 Fan-out Fan-in 菱形图", containers, nodes, edges)


def duplicate_bidirectional_swimlane() -> dict:
    containers = [lane("left", "规划域", "blue"), lane("middle", "调度域", "green"), lane("right", "执行域", "orange")]
    nodes = [
        node("l1", "模型配置", "process", "left"),
        node("l2", "发布部署", "process", "left"),
        node("l3", "AI 助手", "component", "left"),
        node("m1", "任务接收", "process", "middle"),
        node("m2", "资源编排", "process", "middle"),
        node("m3", "状态汇聚", "process", "middle"),
        node("r1", "执行代理", "process", "right"),
        node("r2", "结果回传", "output", "right"),
    ]
    edges = [
        edge("l1", "l2"),
        edge("l2", "l3", evidence="双向协作"),
        edge("l3", "l2"),
        edge("l2", "m1", "cross_container", "发布指令"),
        edge("l2", "m1", "cross_container", "重复发布指令"),
        edge("m1", "l2", "cross_container", "接收确认"),
        edge("m1", "m2"),
        edge("m2", "m3"),
        edge("m2", "r1", "cross_container"),
        edge("r1", "m2", "cross_container"),
        edge("r1", "r2"),
        edge("r2", "l3", "feedback"),
    ]
    return base_ir("Mock 06 重复双向关系泳道图", containers, nodes, edges)


def data_flow_resources() -> dict:
    containers = [
        {"id": "external", "label": "外部系统", "kind": "external_group", "color": "blue", "layout": {"role": "vertical_external"}},
        lane("model", "模型与智能体数据流", "green"),
        lane("experiment", "实验控制数据流", "blue"),
        lane("analysis", "实验分析评估数据流", "purple"),
        {"id": "geo", "label": "地理信息系统与数据资源", "kind": "external_group", "color": "purple", "layout": {"role": "bottom_resource"}},
    ]
    nodes = [
        node("ext", "作战任务规划系统", "external", "external"),
        node("m1", "规划模型库", "data_store", "model"),
        node("m2", "模型训练", "process", "model"),
        node("m3", "AI 实验助手", "component", "model"),
        node("e1", "实验控制台", "process", "experiment"),
        node("e2", "容器管理", "process", "experiment"),
        node("e3", "资源监控", "process", "experiment"),
        node("a1", "实验数据采集", "process", "analysis"),
        node("a2", "指标体系库", "data_store", "analysis"),
        node("a3", "实验分析评估", "process", "analysis"),
        node("a4", "报告模板库", "data_store", "analysis"),
        node("geo_node", "地理信息数据", "data_store", "geo"),
    ]
    edges = [
        edge("ext", "m1", "data", "模型计算数据"),
        edge("m1", "m2", "data"), edge("m2", "m3", "data"), edge("m3", "e1", "cross_container"),
        edge("e1", "e2"), edge("e2", "e3"), edge("e3", "a1", "cross_container"),
        edge("a1", "a2", "data"), edge("a2", "a3", "data"), edge("a4", "a3", "data"),
        edge("geo_node", "m1", "data"), edge("geo_node", "e1", "data"), edge("geo_node", "a3", "data"),
    ]
    return base_ir("Mock 04 数据流程DFD压力图", containers, nodes, edges)


def bottom_resource_star_dfd() -> dict:
    containers = [
        lane("model", "模型层", "blue"),
        lane("control", "控制层", "green"),
        lane("analysis", "分析层", "orange"),
        {"id": "resource", "label": "外部系统与数据资源", "kind": "external_group", "color": "purple", "layout": {"role": "bottom_resource"}},
    ]
    nodes = [
        node("m1", "模型库", "data_store", "model"),
        node("m2", "模型训练", "process", "model"),
        node("c1", "实验控制台", "process", "control"),
        node("c2", "资源监控", "process", "control"),
        node("a1", "数据采集", "process", "analysis"),
        node("a2", "分析评估", "process", "analysis"),
        node("res", "基础数据资源", "data_store", "resource"),
    ]
    edges = [
        edge("m1", "m2", "data"),
        edge("m2", "c1", "cross_container"),
        edge("c1", "c2"),
        edge("c2", "a1", "cross_container"),
        edge("a1", "a2", "data"),
        edge("res", "m1", "data", "基础数据"),
        edge("res", "c1", "data", "基础数据"),
        edge("res", "a2", "data", "基础数据"),
        edge("res", "a1", "data", "基础数据"),
        edge("a2", "c2", "feedback"),
    ]
    return base_ir("Mock 07 数据流程底部资源星型图", containers, nodes, edges)


def compound_group_loop() -> dict:
    containers = [lane("alpha", "模型生产系统", "blue"), lane("beta", "实验推演系统", "green"), lane("gamma", "分析发布系统", "orange")]
    nodes = [
        node("a1", "导入", "process", "alpha"), node("a2", "校验", "process", "alpha"), node("a3", "发布", "process", "alpha"),
        node("a4", "主智能体", "component", "alpha"), node("a5", "从智能体", "component", "alpha"), node("a6", "OODA闭环", "loop", "alpha"),
        node("b1", "启动", "process", "beta"), node("b2", "推演核心", "process", "beta"), node("b3", "采集", "process", "beta"),
        node("b4", "暂停", "control", "beta"), node("b5", "人工干预", "control", "beta"), node("b6", "归档", "process", "beta"),
        node("g1", "评估", "process", "gamma"), node("g2", "图表分析", "process", "gamma"), node("g3", "报告发布", "output", "gamma"),
    ]
    edges = [
        edge("a1", "a2"), edge("a2", "a3"), edge("a3", "a4"), edge("a4", "a5", evidence="双向协作"), edge("a4", "a6", "loop"),
        edge("a3", "b1", "cross_container"), edge("b1", "b2"), edge("b2", "b3", "loop"), edge("b3", "b2", "loop"),
        edge("b4", "b2", "control"), edge("b5", "b2", "control"), edge("b3", "b6"), edge("b6", "g1", "cross_container"),
        edge("g1", "g2"), edge("g2", "g3"), edge("g3", "a4", "feedback"),
    ]
    layout = {
        "groups": [
            {"id": "ga", "label": "智能体协作", "container": "alpha", "box": [36, 250, 360, 150], "nodes": ["a4", "a5", "a6"], "color": "#168038", "fill": "#EAF8EA", "dashed": True},
            {"id": "gb", "label": "推演闭环", "container": "beta", "box": [36, 210, 360, 180], "nodes": ["b2", "b3", "b4", "b5"], "color": "#168038", "fill": "#EAF8EA", "dashed": True},
        ],
        "nodes": {
            "a1": [40, 86, 100, 38],
            "a2": [170, 86, 100, 38],
            "a3": [300, 86, 100, 38],
            "a4": [70, 290, 120, 38],
            "a5": [230, 290, 120, 38],
            "a6": [150, 340, 150, 42],
            "b1": [40, 92, 110, 38],
            "b2": [150, 250, 130, 42],
            "b3": [300, 250, 100, 38],
            "b4": [70, 320, 100, 38],
            "b5": [230, 320, 120, 38],
            "b6": [170, 420, 120, 38],
            "g1": [70, 130, 120, 38],
            "g2": [70, 230, 120, 38],
            "g3": [70, 330, 130, 38],
        },
    }
    return base_ir("Mock 05 Compound Group 闭环图", containers, nodes, edges, layout_profile="compound_swimlane", layout=layout)


def compound_duplicate_edge_stress() -> dict:
    containers = [lane("alpha", "模型系统", "blue"), lane("beta", "控制系统", "green"), lane("gamma", "分析系统", "orange")]
    nodes = [
        node("a1", "配置", "process", "alpha"), node("a2", "发布", "process", "alpha"),
        node("a3", "主智能体", "component", "alpha"), node("a4", "从智能体", "component", "alpha"),
        node("b1", "启动", "process", "beta"), node("b2", "推演核心", "process", "beta"),
        node("b3", "采集", "process", "beta"), node("b4", "暂停/继续", "control", "beta"),
        node("g1", "评估", "process", "gamma"), node("g2", "报告", "output", "gamma"),
    ]
    edges = [
        edge("a1", "a2"),
        edge("a2", "a3"),
        edge("a3", "a4", evidence="双向协作"),
        edge("a4", "a3"),
        edge("a2", "b1", "cross_container"),
        edge("b1", "a2", "cross_container"),
        edge("b1", "b2"),
        edge("b2", "b3"),
        edge("b3", "b2", "loop"),
        edge("b4", "b2", "control"),
        edge("b2", "b4", "control"),
        edge("b3", "g1", "cross_container"),
        edge("g1", "g2"),
        edge("g2", "a3", "feedback"),
    ]
    layout = {
        "groups": [
            {"id": "ga", "label": "智能体协作", "container": "alpha", "box": [42, 205, 350, 160], "nodes": ["a3", "a4"], "color": "#168038", "fill": "#EAF8EA", "dashed": True},
            {"id": "gb", "label": "推演闭环", "container": "beta", "box": [42, 190, 350, 210], "nodes": ["b2", "b3", "b4"], "color": "#168038", "fill": "#EAF8EA", "dashed": True},
        ],
        "nodes": {
            "a1": [55, 88, 110, 38], "a2": [205, 88, 110, 38],
            "a3": [70, 255, 125, 38], "a4": [235, 255, 125, 38],
            "b1": [55, 88, 110, 38], "b2": [155, 245, 130, 42],
            "b3": [295, 245, 95, 38], "b4": [80, 325, 110, 38],
            "g1": [90, 140, 120, 38], "g2": [90, 300, 120, 38],
        },
    }
    return base_ir("Mock 08 Compound 重复边压力图", containers, nodes, edges, layout_profile="compound_swimlane", layout=layout)


def generated_swimlane_case(index: int) -> dict:
    lane_count = 3 + index % 3
    containers = [lane(f"s{index}_l{lane_index}", f"泳道{lane_index + 1}模块", ["blue", "green", "orange", "purple", "blue"][lane_index]) for lane_index in range(lane_count)]
    if index % 2 == 0:
        containers.append({"id": f"s{index}_bus", "label": "事件总线", "kind": "bus", "color": "dark"})
    nodes: list[dict] = []
    edges: list[dict] = []
    for lane_index in range(lane_count):
        count = 4 + (index + lane_index) % 4
        container_id = f"s{index}_l{lane_index}"
        for node_index in range(count):
            kind = "process"
            if node_index == count - 1 and lane_index == lane_count - 1:
                kind = "output"
            elif node_index == 1 and (index + lane_index) % 3 == 0:
                kind = "data_store"
            elif node_index >= count - 2 and lane_index == 1 and index % 2 == 1:
                kind = "control"
            nodes.append(node(f"s{index}_{lane_index}_{node_index}", f"L{lane_index + 1}-{node_index + 1}", kind, container_id))
            if node_index > 0:
                edges.append(edge(f"s{index}_{lane_index}_{node_index - 1}", f"s{index}_{lane_index}_{node_index}"))
        if count >= 5:
            edges.append(edge(f"s{index}_{lane_index}_3", f"s{index}_{lane_index}_1", "loop"))
    for lane_index in range(lane_count - 1):
        edges.append(edge(f"s{index}_{lane_index}_1", f"s{index}_{lane_index + 1}_1", "cross_container"))
        if index % 2 == 0:
            edges.append(edge(f"s{index}_{lane_index}_2", f"s{index}_{lane_index + 1}_3", "cross_container"))
        if index % 3 == 0:
            edges.append(edge(f"s{index}_{lane_index + 1}_2", f"s{index}_{lane_index}_2", "cross_container"))
    if lane_count >= 3:
        edges.append(edge(f"s{index}_{lane_count - 1}_3", f"s{index}_0_0", "feedback"))
    if index % 2 == 0:
        bus_id = f"s{index}_bus_node"
        nodes.append(node(bus_id, "事件总线", "bus", f"s{index}_bus"))
        edges.append(edge(f"s{index}_1_2", bus_id, "cross_container"))
    return base_ir(f"Mock Swimlane {index}", containers, nodes, edges)


def generated_dfd_case(index: int) -> dict:
    containers = [
        lane(f"d{index}_model", "模型数据域", "blue"),
        lane(f"d{index}_control", "控制数据域", "green"),
        lane(f"d{index}_analysis", "分析数据域", "orange"),
        {"id": f"d{index}_resource", "label": "共享数据资源", "kind": "external_group", "color": "purple", "layout": {"role": "bottom_resource"}},
    ]
    if index % 3 == 0:
        containers.insert(0, {"id": f"d{index}_external", "label": "外部任务系统", "kind": "external_group", "color": "blue", "layout": {"role": "vertical_external"}})
    nodes = [
        node(f"d{index}_m_store", "模型库", "data_store", f"d{index}_model"),
        node(f"d{index}_m_train", "模型训练", "process", f"d{index}_model"),
        node(f"d{index}_m_agent", "AI 助手", "component", f"d{index}_model"),
        node(f"d{index}_c_console", "实验控制台", "process", f"d{index}_control"),
        node(f"d{index}_c_resource", "资源监控", "process", f"d{index}_control"),
        node(f"d{index}_c_runner", "运行规划", "process", f"d{index}_control"),
        node(f"d{index}_a_collect", "实验数据采集", "process", f"d{index}_analysis"),
        node(f"d{index}_a_metric", "指标体系库", "data_store", f"d{index}_analysis"),
        node(f"d{index}_a_eval", "实验分析评估", "process", f"d{index}_analysis"),
        node(f"d{index}_resource_node", "基础数据", "data_store", f"d{index}_resource"),
    ]
    if index % 3 == 0:
        nodes.append(node(f"d{index}_external_node", "任务系统", "external", f"d{index}_external"))
    edges = [
        edge(f"d{index}_m_store", f"d{index}_m_train", "data"),
        edge(f"d{index}_m_train", f"d{index}_m_agent", "data"),
        edge(f"d{index}_m_agent", f"d{index}_c_console", "cross_container"),
        edge(f"d{index}_c_console", f"d{index}_c_resource"),
        edge(f"d{index}_c_resource", f"d{index}_c_runner"),
        edge(f"d{index}_c_runner", f"d{index}_a_collect", "cross_container"),
        edge(f"d{index}_a_collect", f"d{index}_a_metric", "data"),
        edge(f"d{index}_a_metric", f"d{index}_a_eval", "data"),
        edge(f"d{index}_resource_node", f"d{index}_m_store", "data"),
        edge(f"d{index}_resource_node", f"d{index}_c_console", "data"),
        edge(f"d{index}_resource_node", f"d{index}_a_eval", "data"),
    ]
    if index % 2 == 0:
        edges.append(edge(f"d{index}_a_eval", f"d{index}_c_resource", "feedback"))
    if index % 3 == 0:
        edges.append(edge(f"d{index}_external_node", f"d{index}_m_store", "data"))
    return base_ir(f"Mock DFD {index}", containers, nodes, edges)


def generated_compound_case(index: int) -> dict:
    containers = [lane(f"g{index}_a", "规划系统", "blue"), lane(f"g{index}_b", "推演系统", "green"), lane(f"g{index}_c", "评估系统", "orange")]
    nodes: list[dict] = []
    edges: list[dict] = []
    layout_nodes: dict[str, list[int]] = {}
    for lane_index, container in enumerate(containers):
        cid = str(container["id"])
        for node_index in range(6):
            node_id = f"g{index}_{lane_index}_{node_index}"
            kind = "control" if node_index in {3, 4} and lane_index == 1 else "process"
            nodes.append(node(node_id, f"G{lane_index + 1}-{node_index + 1}", kind, cid))
        edges.extend([
            edge(f"g{index}_{lane_index}_0", f"g{index}_{lane_index}_1"),
            edge(f"g{index}_{lane_index}_1", f"g{index}_{lane_index}_2"),
            edge(f"g{index}_{lane_index}_3", f"g{index}_{lane_index}_2", "control"),
            edge(f"g{index}_{lane_index}_4", f"g{index}_{lane_index}_2", "control"),
            edge(f"g{index}_{lane_index}_2", f"g{index}_{lane_index}_5"),
        ])
        for node_id, box in {
            f"g{index}_{lane_index}_0": [45, 86, 100, 38],
            f"g{index}_{lane_index}_1": [175, 86, 100, 38],
            f"g{index}_{lane_index}_2": [150, 250, 130, 42],
            f"g{index}_{lane_index}_3": [70, 320, 100, 38],
            f"g{index}_{lane_index}_4": [230, 320, 120, 38],
            f"g{index}_{lane_index}_5": [170, 430, 120, 38],
        }.items():
            layout_nodes[node_id] = box
    edges.extend([
        edge(f"g{index}_0_1", f"g{index}_1_0", "cross_container"),
        edge(f"g{index}_1_5", f"g{index}_2_0", "cross_container"),
        edge(f"g{index}_2_5", f"g{index}_0_2", "feedback"),
    ])
    if index % 2 == 0:
        edges.append(edge(f"g{index}_1_2", f"g{index}_1_1", "loop"))
    layout = {
        "groups": [
            {"id": f"grp_{index}_a", "label": "局部闭环", "container": f"g{index}_b", "box": [38, 220, 360, 170], "nodes": [f"g{index}_1_2", f"g{index}_1_3", f"g{index}_1_4"], "color": "#168038", "fill": "#EAF8EA", "dashed": True},
        ],
        "nodes": layout_nodes,
    }
    return base_ir(f"Mock Compound {index}", containers, nodes, edges, layout_profile="compound_swimlane", layout=layout)


def write_contact_sheets(summary: list[dict]) -> dict[str, str]:
    sheets: dict[str, str] = {}
    grouped: dict[str, list[dict]] = {}
    for item in summary:
        grouped.setdefault(str(item.get("category", "misc")), []).append(item)
    for category, items in grouped.items():
        html_path = OUT_ROOT / f"{category}_contact_sheet.html"
        cards = []
        for item in items:
            png = item.get("png", "")
            cards.append(
                f'<figure><img src="{png}" alt="{item["case"]}"><figcaption>{item["case"]}<br>'
                f'errors={item["errors"]}, severe={item["severe"]}, warnings={item["warnings"]}</figcaption></figure>'
            )
        html_path.write_text(
            "<!doctype html><meta charset='utf-8'><style>"
            "body{font-family:-apple-system,BlinkMacSystemFont,sans-serif;margin:16px;background:#f7f7f7}"
            "h1{font-size:20px}.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}"
            "figure{margin:0;background:white;border:1px solid #ddd;padding:8px}"
            "img{width:100%;display:block}figcaption{font-size:12px;line-height:1.4;margin-top:6px;color:#333}"
            "</style>"
            f"<h1>{category} contact sheet</h1><div class='grid'>{''.join(cards)}</div>",
            encoding="utf-8",
        )
        sheets[category] = str(html_path)
    return sheets


if __name__ == "__main__":
    main()
