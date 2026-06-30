from __future__ import annotations

from typing import Protocol


class RendererNotFoundError(ValueError):
    """未找到匹配 Graphviz renderer。"""


class GraphvizRenderer(Protocol):
    name: str

    def render_dot(self, ir: dict) -> str:
        """把 typed graph IR 渲染为 Graphviz DOT。"""


class DefaultFlowchartGraphvizRenderer:
    name = "default_flowchart_graphviz"

    def render_dot(self, ir: dict) -> str:
        nodes = ir.get("nodes", [])
        edges = ir.get("edges", [])
        branch_layouts = branch_tail_layouts(nodes, edges)
        merge_layouts = merge_head_layouts(nodes, edges)
        ranked_branch_sources = {
            source for source, layout in branch_layouts.items() if _branch_layout_uses_same_rank(layout)
        }
        node_groups = node_group_hints(branch_layouts, edges)
        data_store_hints = data_store_rank_hints(nodes, edges)
        side_output_hints = side_output_rank_hints(nodes, edges)
        start_node_ids = terminal_node_ids(nodes, "start")
        end_node_ids = terminal_node_ids(nodes, "end")
        lines = [
            "digraph G {",
            '  graph [rankdir=TB, bgcolor="white", splines=ortho, nodesep=1.20, ranksep=1.05, pad=0.35];',
            '  node [fontname="Arial", fontsize=14, margin="0.16,0.10", color="#4b5563"];',
            '  edge [fontname="Arial", fontsize=11, color="#374151", arrowsize=0.8, penwidth=1.4, labelfloat=true];',
        ]
        node_by_id = {str(node.get("id", "")): node for node in nodes}
        for node in nodes:
            node_id = quote_id(node.get("id", ""))
            label = escape_label(node_label(node))
            group = node_groups.get(str(node.get("id", "")), "")
            attrs = node_attrs(node, group)
            lines.append(f"  {node_id} [label=\"{label}\", {attrs}];")
        for edge in edges:
            source = quote_id(edge.get("source", ""))
            target = quote_id(edge.get("target", ""))
            label = str(edge.get("label", ""))
            attrs = edge_attrs(edge, label, branch_layouts, merge_layouts, ranked_branch_sources, node_by_id)
            lines.append(f"  {source} -> {target} [{attrs}];")
        branch_rank_targets = branch_rank_hints(branch_layouts)
        for targets in branch_rank_targets:
            lines.append("  { rank=same; " + " ".join(quote_id(item) for item in targets) + " }")
            if len(targets) >= 2:
                minlen = 3 if len(targets) == 2 else 2
                for left, right in zip(targets, targets[1:]):
                    lines.append(
                        f"  {quote_id(left)} -> {quote_id(right)} "
                        f'[style=invis, arrowhead=none, weight=8, minlen={minlen}];'
                    )
        for source_id, end_target_id in terminal_main_rank_hints(nodes, branch_layouts):
            lines.append(
                f"  {quote_id(source_id)} -> {quote_id(end_target_id)} "
                '[style=invis, arrowhead=none, weight=12, minlen=1];'
            )
        for source_id, target_id in data_store_hints:
            lines.append("  { rank=same; " + f"{quote_id(source_id)} {quote_id(target_id)}" + " }")
            lines.append(
                f"  {quote_id(source_id)} -> {quote_id(target_id)} "
                '[style=invis, arrowhead=none, weight=10, minlen=3];'
            )
        for source_id, target_id in side_output_hints:
            lines.append("  { rank=same; " + f"{quote_id(source_id)} {quote_id(target_id)}" + " }")
            lines.append(
                f"  {quote_id(source_id)} -> {quote_id(target_id)} "
                '[style=invis, arrowhead=none, weight=18, minlen=2];'
            )
        if start_node_ids:
            lines.append("  { rank=min; " + " ".join(quote_id(item) for item in start_node_ids) + " }")
        if end_node_ids:
            lines.append("  { rank=max; " + " ".join(quote_id(item) for item in end_node_ids) + " }")
        lines.append("}")
        return "\n".join(lines)


def get_graphviz_renderer(ir: dict) -> GraphvizRenderer:
    diagram_type = ir.get("diagram_type", "")
    visual_profile = ir.get("visual_profile", "")
    if visual_profile == "flowchart":
        return DefaultFlowchartGraphvizRenderer()
    if not visual_profile and "流程图" in diagram_type:
        return DefaultFlowchartGraphvizRenderer()
    raise RendererNotFoundError(
        f"未找到 Graphviz renderer: visual_profile={visual_profile!r}, diagram_type={diagram_type!r}"
    )


def typed_ir_to_dot(ir: dict) -> str:
    return get_graphviz_renderer(ir).render_dot(ir)


def node_attrs(node: dict, group: str = "") -> str:
    kind = node_kind(node)
    group_attr = f'group="{group}", ' if group else ""
    if is_data_store_like(node):
        return f'{group_attr}shape=cylinder, style="filled", fillcolor="#e8f3ec", color="#2f6f4e", penwidth=1.6'
    if kind == "start":
        return f'{group_attr}shape=ellipse, style="filled", fillcolor="#f5f5f5", color="#666666", penwidth=1.6'
    if kind == "end":
        return f'{group_attr}shape=ellipse, style="filled", fillcolor="#f5f5f5", color="#666666", penwidth=1.6'
    if kind == "decision":
        return f'{group_attr}shape=diamond, style="filled", fillcolor="#fff4d6", color="#b7791f", penwidth=1.8'
    if kind == "output":
        return f'{group_attr}shape=box, style="filled", fillcolor="#f8e8e8", color="#9f3a38", penwidth=1.6'
    return f'{group_attr}shape=box, style="filled", fillcolor="#d9eaf7", color="#1f4e79", penwidth=1.6'


def edge_attrs(
    edge: dict,
    label: str,
    branch_layouts: dict[str, dict[str, str]] | None = None,
    merge_layouts: dict[str, dict[str, str]] | None = None,
    ranked_branch_sources: set[str] | None = None,
    node_by_id: dict[str, dict] | None = None,
) -> str:
    port_attrs, tailport, headport = edge_port_attrs(edge, branch_layouts or {}, merge_layouts or {})
    attrs = edge_label_attrs(label, edge, tailport, headport, ranked_branch_sources or set())
    attrs.extend(port_attrs)
    edge_kind = edge.get("kind") or edge.get("relation_type") or "control_flow"
    if edge_kind == "feedback":
        attrs.extend(['style="dashed"', 'color="#7c3aed"', "penwidth=1.4"])
    elif edge_kind == "data_flow":
        attrs.extend(['style="dashed"', 'color="#2f6f4e"', "penwidth=1.2"])
    elif edge_kind == "branch":
        attrs.extend(['color="#374151"', "penwidth=1.5"])
        target = (node_by_id or {}).get(str(edge.get("target", "")), {})
        if node_kind(target) == "end" and tailport != "s":
            attrs.append("constraint=false")
    return ", ".join(attrs)


def quote_id(value: str) -> str:
    safe = str(value).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{safe}"'


def escape_label(value: str) -> str:
    return str(value).replace("\\", "\\\\").replace('"', '\\"')


def escape_xlabel(value: str) -> str:
    return str(value).replace('"', '\\"')


def node_label(node: dict) -> str:
    kind = node_kind(node)
    if not is_data_store_like(node) and kind in {"start", "end"}:
        return "开始" if kind == "start" else "结束"
    return str(node.get("label", node.get("id", "")))


def node_kind(node: dict) -> str:
    return str(node.get("kind") or node.get("semantic_type") or "process")


def is_data_store_like(node: dict) -> bool:
    visual_hint = node.get("visual_hint", "")
    kind = node_kind(node)
    return visual_hint in {"data_store", "database", "cylinder"} or kind == "data_store"


def terminal_node_ids(nodes: list[dict], kind: str) -> list[str]:
    return [
        str(node.get("id", ""))
        for node in nodes
        if str(node.get("id", ""))
        and not is_data_store_like(node)
        and node_kind(node) == kind
    ]


def vertical_label(label: str) -> str:
    return "\\n".join(char for char in label if not char.isspace())


def edge_label_attrs(label: str, edge: dict, tailport: str, headport: str, ranked_branch_sources: set[str]) -> list[str]:
    if not label:
        return ['label=""']
    compact_label = compact_edge_label(label)
    return ['label=""', f'xlabel="{escape_xlabel(compact_label)}"', "fontsize=10"]


def edge_label(label: str, edge: dict, tailport: str, headport: str, ranked_branch_sources: set[str]) -> str:
    return compact_edge_label(label)


def compact_edge_label(label: str, max_chars: int = 4) -> str:
    """Keep flowchart relation labels short enough to avoid line pressing.

    Long Graphviz edge labels on vertical flow lines are prone to being stacked
    over the edge. For flowcharts, the label should be a compact condition or
    relation cue rather than a full phrase. Preserve common semantic phrases
    first; otherwise use the first few non-space characters.
    """
    clean = "".join(str(label).split())
    if len(clean) <= max_chars:
        return clean
    preferred = [
        "不符合",
        "不合格",
        "不通过",
        "未通过",
        "未达标",
        "复测确认",
        "回归验证",
        "补充审查",
        "通过",
        "合格",
        "达标",
        "异常",
        "失败",
        "成功",
        "输出",
        "输入",
        "返回",
        "复测",
        "回归",
        "补充",
    ]
    for phrase in preferred:
        if phrase in clean:
            return phrase[:max_chars]
    return clean[:max_chars]


def edge_label_is_horizontal(edge: dict, tailport: str, headport: str, ranked_branch_sources: set[str]) -> bool:
    source_id = str(edge.get("source", ""))
    edge_kind = edge.get("kind") or edge.get("relation_type") or "control_flow"
    if edge_kind == "data_flow":
        return True
    if edge_kind == "branch":
        return True
    return False


def edge_port_attrs(
    edge: dict,
    branch_layouts: dict[str, dict[str, str]],
    merge_layouts: dict[str, dict[str, str]],
) -> tuple[list[str], str, str]:
    edge_kind = edge.get("kind") or edge.get("relation_type") or "control_flow"
    source_id = str(edge.get("source", ""))
    target_id = str(edge.get("target", ""))
    if edge_kind == "feedback":
        return ["tailport=e", "headport=e", "constraint=false"], "e", "e"
    if edge_kind == "data_flow":
        return ["tailport=e", "headport=w", "constraint=false"], "e", "w"
    sibling_ports = _same_rank_sibling_edge_ports(source_id, target_id, branch_layouts)
    if sibling_ports is not None and edge_kind in {"control_flow", "merge"}:
        tailport, headport = sibling_ports
        return [f"tailport={tailport}", f"headport={headport}", "constraint=false"], tailport, headport
    if edge_kind == "branch" and source_id in branch_layouts:
        tailport = branch_layouts[source_id].get(target_id, "s")
    else:
        tailport = "s"
    headport = merge_layouts.get(target_id, {}).get(source_id, "n")
    return [f"tailport={tailport}", f"headport={headport}"], tailport, headport


def _same_rank_sibling_edge_ports(
    source_id: str,
    target_id: str,
    branch_layouts: dict[str, dict[str, str]],
) -> tuple[str, str] | None:
    for layout in branch_layouts.values():
        if layout.get(source_id) == "w" and layout.get(target_id) == "e":
            return "e", "w"
        if layout.get(source_id) == "e" and layout.get(target_id) == "w":
            return "w", "e"
    return None


def branch_tail_layouts(nodes: list[dict], edges: list[dict]) -> dict[str, dict[str, str]]:
    node_ids = {str(node.get("id", "")) for node in nodes}
    node_by_id = {str(node.get("id", "")): node for node in nodes}
    decisions = {str(node.get("id", "")) for node in nodes if node_kind(node) == "decision"}
    outgoing = _outgoing_edges(edges)
    incoming = _incoming_edges(edges)
    layouts: dict[str, dict[str, str]] = {}
    for decision_id in decisions:
        branches = [
            edge
            for edge in outgoing.get(decision_id, [])
            if (edge.get("kind") or edge.get("relation_type") or "control_flow") == "branch"
        ]
        direct_main_edges = [
            edge
            for edge in outgoing.get(decision_id, [])
            if (edge.get("kind") or edge.get("relation_type") or "control_flow") == "control_flow"
        ]
        feedback_edges = [
            edge
            for edge in outgoing.get(decision_id, [])
            if (edge.get("kind") or edge.get("relation_type") or "control_flow") == "feedback"
        ]
        if direct_main_edges and branches:
            layouts[decision_id] = _side_branch_ports(decision_id, branches, incoming, outgoing)
            continue
        if len(branches) == 1 and feedback_edges:
            target = str(branches[0].get("target", ""))
            if target in node_ids:
                layouts[decision_id] = {target: "s"}
            continue
        if len(branches) != 2:
            continue
        targets = [str(edge.get("target", "")) for edge in branches if str(edge.get("target", "")) in node_ids]
        if len(targets) != 2:
            continue
        upstream_nodes = _reverse_reachable_nodes(decision_id, incoming)
        feedback_targets = [
            target for target in targets if _branch_reaches_upstream(target, decision_id, upstream_nodes, outgoing)
        ]
        if len(feedback_targets) == 1:
            feedback_target = feedback_targets[0]
            main_target = targets[1] if feedback_target == targets[0] else targets[0]
            layouts[decision_id] = {main_target: "s", feedback_target: "e"}
            continue
        end_targets = [target for target in targets if node_kind(node_by_id.get(target, {})) == "end"]
        if len(end_targets) == 1:
            end_target = end_targets[0]
            main_target = targets[1] if end_target == targets[0] else targets[0]
            layouts[decision_id] = {main_target: "s", end_target: "e"}
            continue
        branch_by_target = {str(edge.get("target", "")): edge for edge in branches}
        if _branches_are_balanced(decision_id, targets, outgoing):
            layouts[decision_id] = _balanced_side_ports(targets, branch_by_target)
            continue
        preferred_target = _preferred_main_branch_target(branches)
        if preferred_target in targets and _direct_common_targets(targets, outgoing):
            side_target = targets[1] if preferred_target == targets[0] else targets[0]
            layouts[decision_id] = {
                preferred_target: "s",
                side_target: _side_port_for_branch(branch_by_target.get(side_target, {})),
            }
            continue
        weights = {target: _exclusive_branch_weight(decision_id, target, targets, outgoing) for target in targets}
        heavy_target = max(targets, key=lambda target: weights[target])
        light_target = targets[1] if heavy_target == targets[0] else targets[0]
        layouts[decision_id] = {heavy_target: "s", light_target: _side_port_for_branch(branch_by_target.get(light_target, {}))}
    for source_id, source_edges in outgoing.items():
        if source_id in decisions:
            continue
        branches = [
            edge
            for edge in source_edges
            if (edge.get("kind") or edge.get("relation_type") or "control_flow") == "branch"
        ]
        targets = [str(edge.get("target", "")) for edge in branches if str(edge.get("target", "")) in node_ids]
        if len(targets) < 2:
            continue
        layouts[source_id] = _fanout_ports(targets)
    return layouts


def branch_rank_hints(branch_layouts: dict[str, dict[str, str]]) -> list[list[str]]:
    hints = []
    for layout in branch_layouts.values():
        if _branch_layout_uses_same_rank(layout):
            hints.append(list(layout.keys()))
    return hints


def terminal_main_rank_hints(nodes: list[dict], branch_layouts: dict[str, dict[str, str]]) -> list[tuple[str, str]]:
    node_by_id = {str(node.get("id", "")): node for node in nodes}
    hints: list[tuple[str, str]] = []
    for layout in branch_layouts.values():
        main_end_targets = [
            target_id
            for target_id, port in layout.items()
            if port == "s" and node_kind(node_by_id.get(target_id, {})) == "end"
        ]
        if len(main_end_targets) != 1:
            continue
        end_target_id = main_end_targets[0]
        for target_id, port in layout.items():
            if target_id != end_target_id and port != "s":
                hints.append((target_id, end_target_id))
    return hints


def data_store_rank_hints(nodes: list[dict], edges: list[dict]) -> list[tuple[str, str]]:
    node_by_id = {str(node.get("id", "")): node for node in nodes}
    seen_stores: set[str] = set()
    hints: list[tuple[str, str]] = []
    for edge in edges:
        edge_kind = edge.get("kind") or edge.get("relation_type") or "control_flow"
        if edge_kind != "data_flow":
            continue
        source_id = str(edge.get("source", ""))
        target_id = str(edge.get("target", ""))
        source = node_by_id.get(source_id)
        target = node_by_id.get(target_id)
        if not source or not target:
            continue
        if is_data_store_like(target) and not is_data_store_like(source) and target_id not in seen_stores:
            seen_stores.add(target_id)
            hints.append((source_id, target_id))
    return hints


def side_output_rank_hints(nodes: list[dict], edges: list[dict]) -> list[tuple[str, str]]:
    node_by_id = {str(node.get("id", "")): node for node in nodes}
    hints: list[tuple[str, str]] = []
    for edge in edges:
        edge_kind = edge.get("kind") or edge.get("relation_type") or "control_flow"
        if edge_kind != "data_flow":
            continue
        source = str(edge.get("source", ""))
        target = str(edge.get("target", ""))
        target_node = node_by_id.get(target, {})
        if node_kind(target_node) != "output":
            continue
        if source and target:
            hints.append((source, target))
    return hints


def node_group_hints(branch_layouts: dict[str, dict[str, str]], edges: list[dict] | None = None) -> dict[str, str]:
    groups: dict[str, str] = {}
    preferred_merge_sources = _preferred_merge_sources(branch_layouts, edges or [])
    balanced_merge_edges = _balanced_merge_edges(branch_layouts, edges or [])
    for source_id, layout in branch_layouts.items():
        if len(layout) >= 3 and set(layout.values()) == {"s"}:
            target_ids = list(layout.keys())
            target_id = target_ids[len(target_ids) // 2]
            group = f"group_{source_id}_{target_id}"
            groups[source_id] = group
            groups[target_id] = group
            continue
        for target_id, port in layout.items():
            if port != "s":
                continue
            group = f"group_{source_id}_{target_id}"
            groups[source_id] = group
            groups[target_id] = group
            break
    incoming_flow_count: dict[str, int] = {}
    for edge in edges or []:
        edge_kind = edge.get("kind") or edge.get("relation_type") or "control_flow"
        if edge_kind not in {"control_flow", "merge"}:
            continue
        target_id = str(edge.get("target", ""))
        if target_id:
            incoming_flow_count[target_id] = incoming_flow_count.get(target_id, 0) + 1
    for edge in edges or []:
        edge_kind = edge.get("kind") or edge.get("relation_type") or "control_flow"
        if edge_kind != "control_flow":
            continue
        source_id = str(edge.get("source", ""))
        target_id = str(edge.get("target", ""))
        if not source_id or not target_id:
            continue
        if (source_id, target_id) in balanced_merge_edges:
            continue
        target_group = groups.get(target_id, "")
        target_prefers_source = preferred_merge_sources.get(target_id) == source_id
        if source_id in groups and (
            target_prefers_source
            or target_id not in groups
            or incoming_flow_count.get(target_id, 0) <= 1
            or target_group == f"group_{source_id}_{target_id}"
        ):
            groups[target_id] = groups[source_id]
        elif source_id not in groups and target_id not in groups:
            group = f"group_{source_id}_{target_id}"
            groups[source_id] = group
            groups[target_id] = group
    for source_id, layout in branch_layouts.items():
        source_group = groups.get(source_id, "")
        if not source_group:
            continue
        for target_id, port in layout.items():
            if port == "s" and groups.get(target_id) == f"group_{source_id}_{target_id}":
                groups[target_id] = source_group
    for _ in range(len(edges or []) + len(branch_layouts) + 1):
        changed = False
        for source_id, layout in branch_layouts.items():
            preferred_targets = [target_id for target_id, port in layout.items() if port == "s"]
            if len(preferred_targets) != 1:
                continue
            source_group = groups.get(source_id, "")
            if not source_group:
                continue
            target_id = preferred_targets[0]
            if groups.get(target_id) != source_group:
                groups[target_id] = source_group
                changed = True
        for edge in edges or []:
            edge_kind = edge.get("kind") or edge.get("relation_type") or "control_flow"
            if edge_kind != "control_flow":
                continue
            source_id = str(edge.get("source", ""))
            target_id = str(edge.get("target", ""))
            if preferred_merge_sources.get(target_id) != source_id:
                continue
            source_group = groups.get(source_id, "")
            if source_group and groups.get(target_id) != source_group:
                groups[target_id] = source_group
                changed = True
        if not changed:
            break
    return groups


def _preferred_merge_sources(branch_layouts: dict[str, dict[str, str]], edges: list[dict]) -> dict[str, str]:
    outgoing = _outgoing_edges(edges)
    preferred_sources: dict[str, str] = {}
    for layout in branch_layouts.values():
        preferred_targets = [target_id for target_id, port in layout.items() if port == "s"]
        side_targets = [target_id for target_id, port in layout.items() if port != "s"]
        if len(preferred_targets) != 1 or len(side_targets) != 1:
            continue
        targets = [preferred_targets[0], side_targets[0]]
        for merge_target in _direct_common_targets(targets, outgoing):
            preferred_sources[merge_target] = preferred_targets[0]
    return preferred_sources


def _balanced_merge_edges(branch_layouts: dict[str, dict[str, str]], edges: list[dict]) -> set[tuple[str, str]]:
    outgoing = _outgoing_edges(edges)
    merge_edges: set[tuple[str, str]] = set()
    for layout in branch_layouts.values():
        if set(layout.values()) != {"w", "e"}:
            continue
        targets = list(layout.keys())
        for merge_target in _direct_common_targets(targets, outgoing):
            for target in targets:
                merge_edges.add((target, merge_target))
    return merge_edges


def merge_head_layouts(nodes: list[dict], edges: list[dict]) -> dict[str, dict[str, str]]:
    node_by_id = {str(node.get("id", "")): node for node in nodes}
    incoming = _incoming_edges(edges)
    layouts: dict[str, dict[str, str]] = {}
    for target_id, target_edges in incoming.items():
        merge_edges = [
            edge
            for edge in target_edges
            if (edge.get("kind") or edge.get("relation_type") or "control_flow") == "merge"
        ]
        if 0 < len(merge_edges) < 2:
            merge_edges = [
                edge
                for edge in target_edges
                if (edge.get("kind") or edge.get("relation_type") or "control_flow") != "data_flow"
            ]
        if len(merge_edges) < 2:
            target = node_by_id.get(target_id, {})
            if node_kind(target) != "end":
                continue
            merge_edges = [
                edge
                for edge in target_edges
                if (edge.get("kind") or edge.get("relation_type") or "control_flow") != "data_flow"
            ]
            if len(merge_edges) < 2:
                continue
        sources = [str(edge.get("source", "")) for edge in merge_edges if edge.get("source")]
        if node_kind(node_by_id.get(target_id, {})) == "end" or any(
            (edge.get("kind") or edge.get("relation_type") or "control_flow") == "merge"
            for edge in merge_edges
        ):
            layouts[target_id] = {source: "n" for source in sources}
            continue
        layouts[target_id] = _merge_ports(sources)
    return layouts


def _branch_layout_uses_same_rank(layout: dict[str, str]) -> bool:
    ports = list(layout.values())
    return (len(ports) == 2 and set(ports) == {"w", "e"}) or (len(ports) >= 2 and set(ports) == {"s"})


def _fanout_ports(targets: list[str]) -> dict[str, str]:
    return {target: "s" for target in targets}


def _side_branch_ports(
    decision_id: str,
    branches: list[dict],
    incoming: dict[str, list[dict]],
    outgoing: dict[str, list[dict]],
) -> dict[str, str]:
    targets = [str(edge.get("target", "")) for edge in branches if edge.get("target")]
    upstream_nodes = _reverse_reachable_nodes(decision_id, incoming)
    feedback_targets = {
        target for target in targets if _branch_reaches_upstream(target, decision_id, upstream_nodes, outgoing)
    }
    layout: dict[str, str] = {}
    used_ports: set[str] = set()
    for edge in branches:
        target = str(edge.get("target", ""))
        if not target:
            continue
        if target in feedback_targets:
            port = "e"
        else:
            port = _side_port_for_branch(edge)
        if port in used_ports:
            port = "w" if port == "e" else "e"
        layout[target] = port
        used_ports.add(port)
    return layout


def _side_port_for_branch(edge: dict) -> str:
    label = str(edge.get("label", ""))
    negative_markers = ("不通过", "失败", "废弃", "终止", "退回", "异常", "为零", "越界")
    return "w" if any(marker in label for marker in negative_markers) else "e"


def _balanced_side_ports(targets: list[str], branch_by_target: dict[str, dict]) -> dict[str, str]:
    if len(targets) == 2:
        return {targets[0]: "w", targets[1]: "e"}
    return _fanout_ports(targets)


def _preferred_main_branch_target(branches: list[dict]) -> str | None:
    scored = [
        (str(edge.get("target", "")), _normal_branch_score(str(edge.get("label", ""))))
        for edge in branches
        if edge.get("target")
    ]
    positive = [item for item in scored if item[1] > 0]
    if len(positive) == 1:
        return positive[0][0]
    return None


def _normal_branch_score(label: str) -> int:
    normal_markers = (
        "不为零",
        "未越界",
        "有效",
        "成功",
        "合规",
        "无冲突",
        "不存在",
        "到齐",
        "正常",
        "满足",
    )
    abnormal_markers = (
        "为零",
        "越界",
        "异常",
        "失败",
        "不合格",
        "不完整",
        "缺失",
        "不足",
    )
    if any(marker in label for marker in normal_markers):
        return 1
    if any(marker in label for marker in abnormal_markers):
        return -1
    return 0


def _direct_common_targets(targets: list[str], outgoing: dict[str, list[dict]]) -> set[str]:
    common_targets: set[str] | None = None
    for target in targets:
        next_targets = {
            str(edge.get("target", ""))
            for edge in outgoing.get(target, [])
            if str(edge.get("target", ""))
            and (edge.get("kind") or edge.get("relation_type") or "control_flow") not in {"feedback", "data_flow"}
        }
        if common_targets is None:
            common_targets = next_targets
        else:
            common_targets &= next_targets
    return common_targets or set()


def _merge_ports(sources: list[str]) -> dict[str, str]:
    if len(sources) == 2:
        return {sources[0]: "w", sources[1]: "e"}
    ports = ["w"] + ["n"] * (len(sources) - 2) + ["e"]
    return {source: ports[index] for index, source in enumerate(sources)}


def _branches_are_balanced(decision_id: str, targets: list[str], outgoing: dict[str, list[dict]]) -> bool:
    weights = [_exclusive_branch_weight(decision_id, target, targets, outgoing) for target in targets]
    if min(weights) == 0:
        return max(weights) <= 1
    return max(weights) <= min(weights) * 2


def _exclusive_branch_weight(
    decision_id: str,
    target: str,
    sibling_targets: list[str],
    outgoing: dict[str, list[dict]],
) -> int:
    reachable = _reachable_nodes(target, decision_id, outgoing)
    sibling_reachable = set()
    for sibling in sibling_targets:
        if sibling != target:
            sibling_reachable.update(_reachable_nodes(sibling, decision_id, outgoing))
    return len(reachable - sibling_reachable)


def _reachable_nodes(start: str, stop: str, outgoing: dict[str, list[dict]]) -> set[str]:
    seen = {start}
    stack = [start]
    while stack:
        current = stack.pop()
        for edge in outgoing.get(current, []):
            target = str(edge.get("target", ""))
            if not target or target == stop or target in seen:
                continue
            seen.add(target)
            stack.append(target)
    return seen


def _reverse_reachable_nodes(start: str, incoming: dict[str, list[dict]]) -> set[str]:
    seen: set[str] = set()
    stack = [start]
    while stack:
        current = stack.pop()
        for edge in incoming.get(current, []):
            source = str(edge.get("source", ""))
            if not source or source in seen:
                continue
            seen.add(source)
            stack.append(source)
    return seen


def _branch_reaches_upstream(
    start: str,
    decision_id: str,
    upstream_nodes: set[str],
    outgoing: dict[str, list[dict]],
) -> bool:
    seen = {start}
    stack = [start]
    while stack:
        current = stack.pop()
        for edge in outgoing.get(current, []):
            target = str(edge.get("target", ""))
            if not target:
                continue
            if target == decision_id or target in upstream_nodes:
                return True
            if target in seen:
                continue
            seen.add(target)
            stack.append(target)
    return False


def _outgoing_edges(edges: list[dict]) -> dict[str, list[dict]]:
    outgoing: dict[str, list[dict]] = {}
    for edge in edges:
        outgoing.setdefault(str(edge.get("source", "")), []).append(edge)
    return outgoing


def _incoming_edges(edges: list[dict]) -> dict[str, list[dict]]:
    incoming: dict[str, list[dict]] = {}
    for edge in edges:
        incoming.setdefault(str(edge.get("target", "")), []).append(edge)
    return incoming
