"""draw.io XML 连线注入器（orchestrator）。

数据流（spec §3.2）：raw connections → normalize endpoint field names →
normalize cross_layer endpoints → aggregate → classify into 4 buckets →
route per bucket + place label cells → inject into mxGraphModel.

endpoint 索引构建、cell 读取由 endpoint_map_builder 模块负责。
"""
from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET
from typing import Any

from xml_connection_aggregator import aggregate_connections
from connection_classifier import (
    classify_connections,
    normalize_cross_layer_endpoints,
    normalize_endpoint_field_names,
)
from xml_connection_router import (
    RoutedEdge,
    route_adaptive_blank,
    route_adjacent,
    route_adjacent_section_gap,
    route_adjacent_vertical_stem,
    route_same_layer,
    route_same_layer_top,
    route_same_layer_item_bottom_gap,
    route_same_layer_item_outer_blank,
    route_cross_layer,
    assign_cross_layer_lanes,
)
from xml_connection_label_placer import place_label
from endpoint_map_builder import (
    RenderedCell,
    read_rendered_cells,
    cell_by_id,
    build_endpoint_map,
    resolve_endpoint_id,
)
from xml_edge_emitter import (
    emit_edge_from_routed,
    emit_label_cell,
    anchor_coord,
    compute_layout_box,
)
from canvas_expander import expand_canvas_for_cross_layer

logger = logging.getLogger(__name__)


def inject_connections_into_drawio_xml(architecture: dict[str, Any], xml_text: str) -> str:
    """把 architecture.connections 注入 draw.io XML。

    找不到端点时跳过该连接并记录 warning，不影响主体架构图渲染。
    """
    raw_connections = architecture.get("connections") or []
    # Step 0：endpoint 字段命名 fallback：LLM 可能输出 "name" 而非 "section"/"item"
    field_normalized = normalize_endpoint_field_names(raw_connections)
    # Step 1：cross_layer 端点 normalize 到 layer/layer（spec §4.4，在 aggregate 之前）
    normalized = normalize_cross_layer_endpoints(field_normalized, architecture)
    # Step 2：Phase 4 阈值 ≥3（同对 section 下 ≥3 个 item→item 才汇集为 section→section）
    aggregated = aggregate_connections(normalized, threshold=3)
    # Step 3：分桶（4 桶都带 _src_idx / _dst_idx，供 Phase 5 lane 分配）
    buckets = classify_connections(aggregated, architecture)
    if not (buckets["adjacent"] or buckets["same_layer"] or buckets["cross_layer"]):
        return xml_text

    # Step 4：提前 assign cross_layer lane，统计左右 lane 数，给 canvas 让出 gutter。
    # 必须在 read_rendered_cells 之前 expand，否则 cells 用旧坐标 routing 会落到 viewBox 外。
    root = ET.fromstring(xml_text)
    root_elem = root.find("./diagram/mxGraphModel/root")
    if root_elem is None:
        logger.warning("connection_inject_skipped reason=mxGraph_root_not_found")
        return xml_text

    initial_cells = read_rendered_cells(root_elem)
    initial_endpoint_map = build_endpoint_map(architecture, initial_cells)
    cross_with_lanes = assign_cross_layer_lanes(buckets["cross_layer"])
    num_left_lanes = sum(1 for c in cross_with_lanes if c.get("side") == "left")
    num_right_lanes = sum(1 for c in cross_with_lanes if c.get("side") == "right")
    deferred_adjacent = [
        c for c in buckets["adjacent"]
        if _should_defer_adjacent_inner_section(c, initial_cells, initial_endpoint_map, architecture)
    ]
    regular_adjacent = [
        c for c in buckets["adjacent"]
        if not _should_defer_adjacent_inner_section(c, initial_cells, initial_endpoint_map, architecture)
    ]
    adjacent_left_outer_count = sum(
        1 for c in regular_adjacent if _should_route_adjacent_left_outer(c)
    )

    if num_left_lanes > 0 or num_right_lanes > 0 or adjacent_left_outer_count > 0:
        expand_canvas_for_cross_layer(root, num_left_lanes + adjacent_left_outer_count, num_right_lanes)
        root_elem = root.find("./diagram/mxGraphModel/root")
    if root_elem is None:
        logger.warning("connection_inject_skipped reason=mxGraph_root_not_found")
        return xml_text

    cells = read_rendered_cells(root_elem)
    endpoint_map = build_endpoint_map(architecture, cells)

    appended = 0
    # Phase 2：adjacent 桶走 router + label_placer（独立 mxCell label）
    adjacent_left_outer_index = 0
    for index, connection in enumerate(regular_adjacent):
        if not _is_supported_connection(connection):
            logger.warning(
                "connection_skipped id=%r reason=unsupported_endpoint_levels",
                connection.get("id"),
            )
            continue
        source_id = resolve_endpoint_id(connection.get("source"), endpoint_map)
        target_id = resolve_endpoint_id(connection.get("target"), endpoint_map)
        if not source_id or not target_id or source_id == target_id:
            logger.warning(
                "connection_skipped id=%r reason=endpoint_resolve_failed source=%r target=%r",
                connection.get("id"), source_id, target_id,
            )
            continue
        source_cell = cell_by_id(cells, source_id)
        target_cell = cell_by_id(cells, target_id)
        if not source_cell or not target_cell:
            continue
        # Issue 3: layer-wide section banner（占满整层宽）作端点时，直线必然穿过
        # 该层内部其他 cells。把端点 swap 为 layer cell，让直线只跨 layer 间 gap。
        source_layer_name = str((connection.get("source") or {}).get("layer", "")).strip()
        target_layer_name = str((connection.get("target") or {}).get("layer", "")).strip()
        raw_source_id = source_id
        raw_target_id = target_id
        raw_source_cell = source_cell
        raw_target_cell = target_cell
        source_cell, source_id = _maybe_swap_to_layer_cell(
            source_cell, source_layer_name, endpoint_map, cells,
        )
        target_cell, target_id = _maybe_swap_to_layer_cell(
            target_cell, target_layer_name, endpoint_map, cells,
        )
        if source_id == target_id:
            logger.warning(
                "connection_skipped id=%r reason=swap_collapsed_endpoints layer=%r",
                connection.get("id"), source_layer_name,
            )
            continue
        conn_id = _connection_cell_id(connection, index)
        route_on_right_outer_lane = (
            _was_swapped_to_layer(raw_source_id, source_id)
            and _was_swapped_to_layer(raw_target_id, target_id)
            and _layer_section_count(architecture, source_layer_name) > 1
        )
        route_on_left_outer_lane = _should_route_adjacent_left_outer(connection)
        route_on_vertical_stem = (
            not _was_swapped_to_layer(raw_source_id, source_id)
            and not _was_swapped_to_layer(raw_target_id, target_id)
            and _should_route_adjacent_vertical_stem(connection, source_cell, target_cell)
        )
        adjacent_label_side: str | None = None
        adjacent_label_polyline: list[tuple[float, float]] | None = None
        if route_on_right_outer_lane:
            source_section = _section_box_for_header(raw_source_cell, cells)
            target_section = _section_box_for_header(raw_target_cell, cells)
            if source_section is not None and target_section is not None:
                source_cell = source_section
                source_id = source_section.cell_id
                target_cell = target_section
                target_id = target_section.cell_id
            routed = route_cross_layer(
                source_cell, target_cell,
                layout=compute_layout_box(cells),
                side="right",
                lane_index=0,
                margin=44.0,
            )
        elif route_on_left_outer_lane:
            source_section = _section_box_for_header(raw_source_cell, cells)
            target_section = _section_box_for_header(raw_target_cell, cells)
            if source_section is not None and target_section is not None:
                source_cell = source_section
                source_id = source_section.cell_id
                target_cell = target_section
                target_id = target_section.cell_id
            source_layer_cell = cell_by_id(cells, endpoint_map.get(("layer", source_layer_name), ""))
            target_layer_cell = cell_by_id(cells, endpoint_map.get(("layer", target_layer_name), ""))
            if source_layer_cell is not None and target_layer_cell is not None:
                routed = _route_adjacent_reverse_via_layer_gap_gutter(
                    source_cell, target_cell, source_layer_cell, target_layer_cell, cells,
                )
                if len(routed.waypoints) >= 3:
                    adjacent_label_polyline = [routed.waypoints[1], routed.waypoints[2]]
                    adjacent_label_side = "right"
            else:
                routed = route_cross_layer(
                    source_cell, target_cell,
                    layout=compute_layout_box(cells),
                    side="left",
                    lane_index=num_left_lanes + adjacent_left_outer_index,
                    margin=44.0,
                )
                adjacent_left_outer_index += 1
        elif route_on_vertical_stem:
            routed = route_adjacent_vertical_stem(source_cell, target_cell)
        else:
            routed = route_adjacent(source_cell, target_cell)
        if not (route_on_right_outer_lane or route_on_left_outer_lane or route_on_vertical_stem):
            routed = _adaptive_route_with_fallback(
                source_cell,
                target_cell,
                routed,
                cells,
                endpoint_ids={source_id, target_id},
            )
            adjacent_label_polyline = None
            adjacent_label_side = _label_side_for_routed(source_cell, target_cell, routed, cells) or adjacent_label_side
        emit_edge_from_routed(
            root_elem, conn_id, source_id, target_id, routed, connection,
            strict_waypoints=(
                route_on_right_outer_lane
                or route_on_left_outer_lane
                or route_on_vertical_stem
                or bool(routed.waypoints)
            ),
        )
        appended += 1
        # 独立 label cell：polyline = [src_anchor, *waypoints, dst_anchor]
        src_anchor = anchor_coord(source_cell, routed.exit_x, routed.exit_y)
        dst_anchor = anchor_coord(target_cell, routed.entry_x, routed.entry_y)
        polyline = [src_anchor, *routed.waypoints, dst_anchor]
        label_polyline = None
        if adjacent_label_polyline is not None:
            label_polyline = adjacent_label_polyline
        elif route_on_left_outer_lane and len(routed.waypoints) >= 2:
            label_polyline = [routed.waypoints[0], routed.waypoints[1]]
        elif route_on_right_outer_lane and len(routed.waypoints) >= 2:
            label_polyline = [routed.waypoints[0], routed.waypoints[1]]
        elif route_on_vertical_stem and len(routed.waypoints) >= 3:
            label_polyline = [routed.waypoints[1], routed.waypoints[2]]
        label_text = _connection_label(connection)
        if route_on_vertical_stem and _connection_level(connection) == "layer":
            label_polyline = _ensure_vertical_label_span(label_polyline or polyline, label_text)
        label_side = "auto"
        if route_on_right_outer_lane:
            label_side = "right"
        elif adjacent_label_side is not None:
            label_side = adjacent_label_side
        elif route_on_left_outer_lane:
            label_side = "left"
        elif route_on_vertical_stem and _connection_level(connection) == "layer":
            label_side = "tight_vertical"
        label_cell = place_label(
            label_text, label_polyline or polyline, edge_id=conn_id,
            side=label_side,
        )
        if label_cell is not None:
            emit_label_cell(root_elem, label_cell)

    # Phase 3：same_layer 桶走 route_same_layer + 独立 label cell
    same_offset = len(regular_adjacent)
    same_layer_lane_counts: dict[tuple[str, str, str], int] = {}
    for index, connection in enumerate(buckets["same_layer"]):
        if not _is_supported_connection(connection):
            logger.warning(
                "connection_skipped id=%r reason=unsupported_endpoint_levels",
                connection.get("id"),
            )
            continue
        source_id = resolve_endpoint_id(connection.get("source"), endpoint_map)
        target_id = resolve_endpoint_id(connection.get("target"), endpoint_map)
        if not source_id or not target_id or source_id == target_id:
            logger.warning(
                "connection_skipped id=%r reason=endpoint_resolve_failed source=%r target=%r",
                connection.get("id"), source_id, target_id,
            )
            continue
        source_cell = cell_by_id(cells, source_id)
        target_cell = cell_by_id(cells, target_id)
        if not source_cell or not target_cell:
            continue
        between = _sections_between_in_same_layer(
            connection, cells, source_cell, target_cell, endpoint_map, architecture,
        )
        lane_index = _same_layer_lane_index(connection, same_layer_lane_counts) if between else 0
        label_side = "auto"
        label_polyline: list[tuple[float, float]] | None = None
        if between and _connection_level(connection) == "item":
            if lane_index % 2 == 0:
                routed = route_same_layer_item_bottom_gap(
                    source_cell,
                    target_cell,
                    bottom_gap=11.0 + (lane_index // 2) * 24.0,
                )
            else:
                routed = route_same_layer_top(
                    source_cell,
                    target_cell,
                    top_margin=9.0 + (lane_index // 2) * 20.0,
                )
            label_side = "compact" if lane_index % 2 == 0 else "compact_below"
        elif lane_index > 0 and _connection_level(connection) == "item":
            routed = route_same_layer_top(
                source_cell,
                target_cell,
                top_margin=8.0 + (lane_index - 1) * 20.0,
            )
        elif between and _connection_level(connection) == "section":
            routed = route_same_layer_top(
                source_cell,
                target_cell,
                top_margin=8.0,
            )
            label_side = "compact"
        else:
            routed = route_same_layer(
                source_cell,
                target_cell,
                between_sections=between,
                bottom_margin=8.0,
            )
        if _connection_level(connection) != "item" or not between:
            routed = _adaptive_route_with_fallback(
                source_cell,
                target_cell,
                routed,
                cells,
                endpoint_ids={source_id, target_id},
            )
            adaptive_side = _label_side_for_routed(source_cell, target_cell, routed, cells)
            if adaptive_side is not None:
                label_side = adaptive_side
        conn_id = _connection_cell_id(connection, same_offset + index)
        # same_layer 跨 section 时 route_same_layer 输出 2 个 waypoint 构成正交折线，
        # 必须落盘（strict）保证 SVG 走下方避开 section header。
        # 同层相邻无 waypoint，strict 不影响。
        emit_edge_from_routed(
            root_elem, conn_id, source_id, target_id, routed, connection,
            strict_waypoints=bool(routed.waypoints),
            compact_arrow=between and _connection_level(connection) == "item",
        )
        appended += 1
        # label：polyline 端点用同层锚点真实坐标
        src_anchor = anchor_coord(source_cell, routed.exit_x, routed.exit_y)
        dst_anchor = anchor_coord(target_cell, routed.entry_x, routed.entry_y)
        polyline = [src_anchor, *routed.waypoints, dst_anchor]
        label_text = _connection_label(connection)
        label_cell = place_label(label_text, label_polyline or polyline, edge_id=conn_id, side=label_side)
        if label_cell is not None:
            emit_label_cell(root_elem, label_cell)

    # Phase 5：cross_layer 桶走 route_cross_layer + lane 分配 + 竖向 label
    # cross_with_lanes 在 Step 4 已计算完毕，此处直接复用。
    cross_offset = same_offset + len(buckets["same_layer"])
    layout_box = compute_layout_box(cells)
    for index, connection in enumerate(cross_with_lanes):
        source_id = endpoint_map.get(("layer", str((connection.get("source") or {}).get("layer", "")).strip()))
        target_id = endpoint_map.get(("layer", str((connection.get("target") or {}).get("layer", "")).strip()))
        raw_source_id = _resolve_cross_layer_visual_endpoint_id(connection.get("_raw_source"), endpoint_map, cells)
        raw_target_id = _resolve_cross_layer_visual_endpoint_id(connection.get("_raw_target"), endpoint_map, cells)
        if raw_source_id:
            source_id = raw_source_id
        if raw_target_id:
            target_id = raw_target_id
        if not source_id or not target_id or source_id == target_id:
            logger.warning(
                "connection_skipped id=%r reason=cross_layer_endpoint_not_found source=%r target=%r",
                connection.get("id"), source_id, target_id,
            )
            continue
        source_cell = cell_by_id(cells, source_id)
        target_cell = cell_by_id(cells, target_id)
        if not source_cell or not target_cell:
            continue
        routed = route_cross_layer(
            source_cell, target_cell,
            layout=layout_box,
            side=connection["side"],
            lane_index=connection["lane_index"],
            margin=44.0,
        )
        conn_id = _connection_cell_id(connection, cross_offset + index)
        # cross_layer 必须用 strict_waypoints：同源/同目标的两条 edge 在
        # orthogonalEdgeStyle 下会被 drawio CLI 归一化重合，导致 lane 区分失效。
        emit_edge_from_routed(
            root_elem, conn_id, source_id, target_id, routed, connection,
            strict_waypoints=True,
        )
        appended += 1
        # 竖向 label：polyline 端点用 layer cell 左/右中点（与锚点一致）
        src_anchor = anchor_coord(source_cell, routed.exit_x, routed.exit_y)
        dst_anchor = anchor_coord(target_cell, routed.entry_x, routed.entry_y)
        polyline = [src_anchor, *routed.waypoints, dst_anchor]
        label_text = _connection_label(connection)
        label_polyline = routed.waypoints if len(routed.waypoints) >= 2 else polyline
        label_cell = place_label(label_text, label_polyline, edge_id=conn_id, side=connection["side"])
        if label_cell is not None:
            emit_label_cell(root_elem, label_cell)

    # Phase 6：相邻层内侧 section 回连后置渲染。
    # 这类线从 section 上/下边进出，并使用两层之间的空白通道，避免从内侧 section 左右边横穿内容。
    deferred_offset = cross_offset + len(cross_with_lanes)
    for index, connection in enumerate(deferred_adjacent):
        if not _is_supported_connection(connection):
            logger.warning(
                "connection_skipped id=%r reason=unsupported_endpoint_levels",
                connection.get("id"),
            )
            continue
        source_id = resolve_endpoint_id(connection.get("source"), endpoint_map)
        target_id = resolve_endpoint_id(connection.get("target"), endpoint_map)
        if not source_id or not target_id or source_id == target_id:
            logger.warning(
                "connection_skipped id=%r reason=endpoint_resolve_failed source=%r target=%r",
                connection.get("id"), source_id, target_id,
            )
            continue
        source_cell = cell_by_id(cells, source_id)
        target_cell = cell_by_id(cells, target_id)
        if not source_cell or not target_cell:
            continue
        source_section = _section_box_for_header(source_cell, cells) or source_cell
        target_section = _section_box_for_header(target_cell, cells) or target_cell
        routed = route_adjacent_section_gap(source_section, target_section)
        conn_id = _connection_cell_id(connection, deferred_offset + index)
        emit_edge_from_routed(
            root_elem, conn_id,
            source_section.cell_id, target_section.cell_id,
            routed, connection,
            strict_waypoints=True,
        )
        appended += 1
        src_anchor = anchor_coord(source_section, routed.exit_x, routed.exit_y)
        dst_anchor = anchor_coord(target_section, routed.entry_x, routed.entry_y)
        polyline = [src_anchor, *routed.waypoints, dst_anchor]
        label_text = _connection_label(connection)
        label_polyline = _layer_gap_label_polyline(polyline, label_text)
        label_cell = place_label(label_text, label_polyline, edge_id=conn_id, side="compact")
        if label_cell is not None:
            emit_label_cell(root_elem, label_cell)

    if appended == 0:
        return xml_text
    return ET.tostring(root, encoding="unicode")


LAYER_WIDE_BANNER_RATIO = 0.8  # cell.width / layer_cell.width 阈值，>= 视为 layer-wide banner


def _maybe_swap_to_layer_cell(
    cell: RenderedCell,
    layer_name: str,
    endpoint_map: dict[tuple[str, ...], str],
    cells: list[RenderedCell],
    threshold: float = LAYER_WIDE_BANNER_RATIO,
) -> tuple[RenderedCell, str]:
    """如果 cell 是 layer-wide section banner（width >= 该 layer cell.width × threshold），
    替换为 layer cell（avoid direct line cutting through layer 内部其他 cells）。

    返回 (effective_cell, effective_cell_id)。不触发 swap 时原样返回。
    """
    if not layer_name:
        return cell, cell.cell_id
    layer_cell_id = endpoint_map.get(("layer", layer_name))
    if not layer_cell_id or layer_cell_id == cell.cell_id:
        return cell, cell.cell_id
    layer_cell = cell_by_id(cells, layer_cell_id)
    if layer_cell is None or layer_cell.width <= 0:
        return cell, cell.cell_id
    if cell.width >= layer_cell.width * threshold:
        return layer_cell, layer_cell.cell_id
    return cell, cell.cell_id


def _was_swapped_to_layer(original_id: str, effective_id: str) -> bool:
    return original_id != effective_id and effective_id.startswith("layer_bg_")


def _section_box_for_header(header_cell: RenderedCell, cells: list[RenderedCell]) -> RenderedCell | None:
    """由 section header 找到同一个 section 的外框 cell。"""
    candidates = [
        cell
        for cell in cells
        if cell.cell_id.startswith("section_box_")
        and not cell.value
        and cell.contains(header_cell)
    ]
    if not candidates:
        return None
    return min(candidates, key=lambda cell: cell.width * cell.height)


def _resolve_cross_layer_visual_endpoint_id(
    endpoint: Any,
    endpoint_map: dict[tuple[str, ...], str],
    cells: list[RenderedCell],
) -> str | None:
    """跨层连接视觉端点：优先落到原始 section 外框，避免退化成整层边界。"""
    if not isinstance(endpoint, dict):
        return None
    level = str(endpoint.get("level", "")).strip()
    layer = str(endpoint.get("layer", "")).strip()
    section = str(endpoint.get("section", "")).strip()
    if level not in {"section", "item"} or not layer or not section:
        return None
    section_id = endpoint_map.get(("section", layer, section))
    if not section_id:
        return None
    section_cell = cell_by_id(cells, section_id)
    if section_cell is None:
        return None
    section_box = _section_box_for_header(section_cell, cells)
    return section_box.cell_id if section_box is not None else section_id


def _adaptive_route_with_fallback(
    source: RenderedCell,
    target: RenderedCell,
    preferred: RoutedEdge,
    cells: list[RenderedCell],
    endpoint_ids: set[str],
) -> RoutedEdge:
    obstacles = _route_obstacles(cells, source, target, endpoint_ids)
    return route_adaptive_blank(
        source,
        target,
        obstacles=obstacles,
        layout=compute_layout_box(cells),
        preferred_routes=[preferred],
    )


def _route_obstacles(
    cells: list[RenderedCell],
    source: RenderedCell,
    target: RenderedCell,
    endpoint_ids: set[str],
) -> list[RenderedCell]:
    obstacles: list[RenderedCell] = []
    for cell in cells:
        if cell.cell_id in endpoint_ids:
            continue
        if source.contains(cell) or target.contains(cell):
            continue
        if cell.contains(source) or cell.contains(target):
            continue
        if cell.cell_id.startswith(("item_", "section_header_", "layer_label_")):
            obstacles.append(cell)
    return obstacles


def _label_side_for_routed(
    source: RenderedCell,
    target: RenderedCell,
    routed: RoutedEdge,
    cells: list[RenderedCell],
) -> str | None:
    polyline = [
        anchor_coord(source, routed.exit_x, routed.exit_y),
        *routed.waypoints,
        anchor_coord(target, routed.entry_x, routed.entry_y),
    ]
    segment = _longest_segment(polyline)
    if segment is None:
        return None
    p1, p2 = segment
    if abs(p1[0] - p2[0]) > 1.0:
        return None
    layout = compute_layout_box(cells)
    x = (p1[0] + p2[0]) / 2
    if x < layout["min_left_edge"]:
        return "left"
    if x > layout["max_right_edge"]:
        return "right"
    return None


def _longest_segment(
    polyline: list[tuple[float, float]],
) -> tuple[tuple[float, float], tuple[float, float]] | None:
    if len(polyline) < 2:
        return None
    longest: tuple[tuple[float, float], tuple[float, float]] | None = None
    longest_len = -1.0
    for p1, p2 in zip(polyline, polyline[1:]):
        length = abs(p2[0] - p1[0]) + abs(p2[1] - p1[1])
        if length > longest_len:
            longest = (p1, p2)
            longest_len = length
    return longest


def _layer_section_count(architecture: dict[str, Any], layer_name: str) -> int:
    for layer in architecture.get("layers") or []:
        if not isinstance(layer, dict):
            continue
        if str(layer.get("name", "")).strip() == layer_name:
            sections = layer.get("sections") or []
            return len(sections) if isinstance(sections, list) else 0
    return 0


def _sections_between_in_same_layer(
    connection: dict[str, Any],
    cells: list[RenderedCell],
    source_cell: RenderedCell,
    target_cell: RenderedCell,
    endpoint_map: dict[tuple[str, ...], str],
    architecture: dict[str, Any],
) -> list[RenderedCell]:
    """找同 layer 内夹在 source/target X 区间的 section cells（用于 route_same_layer 跨 section 判定）。

    item→item 同 layer 跨 section 时，endpoint cell 是 item 但 between 仍按 section 计算。
    """
    src_layer = str((connection.get("source") or {}).get("layer", "")).strip()
    layers = architecture.get("layers") or []
    layer_obj = next(
        (l for l in layers if isinstance(l, dict) and str(l.get("name", "")).strip() == src_layer),
        None,
    )
    if not layer_obj:
        return []
    layer_section_cells: list[RenderedCell] = []
    excluded_ids = {source_cell.cell_id, target_cell.cell_id}
    for s in layer_obj.get("sections") or []:
        if not isinstance(s, dict):
            continue
        title = str(s.get("title", "")).strip()
        cell_id = endpoint_map.get(("section", src_layer, title))
        if not cell_id or cell_id in excluded_ids:
            continue
        section_cell = cell_by_id(cells, cell_id)
        if section_cell is not None:
            layer_section_cells.append(section_cell)
    src_x_center = source_cell.x + source_cell.width / 2
    dst_x_center = target_cell.x + target_cell.width / 2
    x_min, x_max = sorted([src_x_center, dst_x_center])
    return [c for c in layer_section_cells if x_min < c.x + c.width / 2 < x_max]


def _same_layer_lane_index(
    connection: dict[str, Any],
    lane_counts: dict[tuple[str, str, str], int],
) -> int:
    source = connection.get("source") or {}
    target = connection.get("target") or {}
    layer_name = str(source.get("layer", "")).strip()
    source_section = str(source.get("section", "")).strip()
    target_section = str(target.get("section", "")).strip()
    key = (layer_name, source_section, target_section)
    lane_index = lane_counts.get(key, 0)
    lane_counts[key] = lane_index + 1
    return lane_index


def _ensure_vertical_label_span(
    polyline: list[tuple[float, float]],
    text: str,
) -> list[tuple[float, float]]:
    """layer->layer 间隙过窄时，仅扩大 label 定位参考段，保证竖排文字可见。"""
    if len(polyline) < 2 or not text:
        return polyline
    p1, p2 = polyline[0], polyline[-1]
    if abs(p1[0] - p2[0]) > 1.0:
        return polyline
    x = (p1[0] + p2[0]) / 2
    mid_y = (p1[1] + p2[1]) / 2
    min_height = max(24.0, len(text) * 14.0 + 4.0)
    current_height = abs(p2[1] - p1[1])
    if current_height >= min_height:
        return polyline
    half = min_height / 2
    return [(x, mid_y - half), (x, mid_y + half)]


def _layer_gap_label_polyline(
    polyline: list[tuple[float, float]],
    text: str,
) -> list[tuple[float, float]]:
    """为相邻层 section 空白通道构造水平 label 参考段。

    当上下 section 垂直对齐时，真实折线最长段可能是很短的竖线；
    用层间 y 坐标生成一段只用于 label 定位的水平线，避免文字贴进 section。
    """
    if len(polyline) < 2:
        return polyline
    mid_y = (polyline[0][1] + polyline[-1][1]) / 2
    x_values = [point[0] for point in polyline]
    min_x = min(x_values)
    max_x = max(x_values)
    if max_x - min_x < 48.0:
        center_x = (min_x + max_x) / 2
        half_width = max(32.0, len(text) * 5.0)
        min_x = center_x - half_width
        max_x = center_x + half_width
    return [(min_x, mid_y), (max_x, mid_y)]


def _route_adjacent_reverse_via_layer_gap_gutter(
    source: RenderedCell,
    target: RenderedCell,
    source_layer: RenderedCell,
    target_layer: RenderedCell,
    cells: list[RenderedCell],
) -> RoutedEdge:
    """下层 section 回连上层 section：走层间空白，再走左侧内容 gutter。"""
    source_x = source.x + source.width / 2
    target_y = target.y + target.height / 2
    gap_y = (target_layer.y + target_layer.height + source_layer.y) / 2
    lane_x = _left_content_gutter_x(cells)
    return RoutedEdge(
        source_cell_id=source.cell_id,
        target_cell_id=target.cell_id,
        exit_x="0.5", exit_y="0",
        entry_x="0", entry_y="0.5",
        waypoints=[
            (source_x, gap_y),
            (lane_x, gap_y),
            (lane_x, target_y),
        ],
    )


def _left_content_gutter_x(cells: list[RenderedCell]) -> float:
    section_lefts = [
        cell.x
        for cell in cells
        if cell.cell_id.startswith("section_box_")
    ]
    if not section_lefts:
        return compute_layout_box(cells)["min_left_edge"] - 20.0
    content_left = min(section_lefts)
    label_rights = [
        cell.x + cell.width
        for cell in cells
        if cell.cell_id.startswith("layer_label_")
    ]
    if not label_rights:
        return content_left - 10.0
    label_right = max(right for right in label_rights if right < content_left) if any(right < content_left for right in label_rights) else min(label_rights)
    return (label_right + content_left) / 2


def _is_supported_connection(connection: dict[str, Any]) -> bool:
    source = connection.get("source")
    target = connection.get("target")
    if not isinstance(source, dict) or not isinstance(target, dict):
        return False
    source_level = str(source.get("level", "")).strip()
    target_level = str(target.get("level", "")).strip()
    return source_level in {"layer", "section", "item"} and source_level == target_level


def _connection_level(connection: dict[str, Any]) -> str:
    source = connection.get("source")
    if not isinstance(source, dict):
        return ""
    return str(source.get("level", "")).strip()


def _should_defer_adjacent_inner_section(
    connection: dict[str, Any],
    cells: list[RenderedCell],
    endpoint_map: dict[tuple[str, ...], str],
    architecture: dict[str, Any],
) -> bool:
    """相邻层非整层 section 连接，后置到层间空白通道绘制。"""
    source = connection.get("source")
    target = connection.get("target")
    if not isinstance(source, dict) or not isinstance(target, dict):
        return False
    if str(source.get("level", "")).strip() != "section":
        return False
    if str(target.get("level", "")).strip() != "section":
        return False
    if _endpoint_is_layer_wide_section(source, cells, endpoint_map):
        return False
    if _endpoint_is_layer_wide_section(target, cells, endpoint_map):
        return False
    if int(connection.get("_src_idx", -1)) >= int(connection.get("_dst_idx", -1)):
        return False
    return (
        not _section_is_on_rendered_left_edge(source, cells, endpoint_map, architecture)
        or not _section_is_on_rendered_left_edge(target, cells, endpoint_map, architecture)
    )


def _endpoint_is_layer_wide_section(
    endpoint: dict[str, Any],
    cells: list[RenderedCell],
    endpoint_map: dict[tuple[str, ...], str],
    threshold: float = LAYER_WIDE_BANNER_RATIO,
) -> bool:
    """判断 section header 是否接近整层宽度，保留既有外侧 lane / layer swap 逻辑。"""
    layer_name = str(endpoint.get("layer", "")).strip()
    section_name = str(endpoint.get("section", "")).strip()
    if not layer_name or not section_name:
        return False
    section_cell_id = endpoint_map.get(("section", layer_name, section_name))
    layer_cell_id = endpoint_map.get(("layer", layer_name))
    if not section_cell_id or not layer_cell_id:
        return False
    section_cell = cell_by_id(cells, section_cell_id)
    layer_cell = cell_by_id(cells, layer_cell_id)
    if section_cell is None or layer_cell is None or layer_cell.width <= 0:
        return False
    return section_cell.width >= layer_cell.width * threshold


def _should_route_adjacent_left_outer(connection: dict[str, Any]) -> bool:
    """下层 section 指向上层 section 时走左侧外绕。"""
    source = connection.get("source")
    target = connection.get("target")
    if not isinstance(source, dict) or not isinstance(target, dict):
        return False
    if str(source.get("level", "")).strip() != "section":
        return False
    if str(target.get("level", "")).strip() != "section":
        return False
    return int(connection.get("_src_idx", -1)) > int(connection.get("_dst_idx", -1))


def _should_route_adjacent_vertical_stem(
    connection: dict[str, Any],
    source_cell: RenderedCell,
    target_cell: RenderedCell,
) -> bool:
    """相邻层 section/layer 自上向下时，用带短延伸和竖向主段的连接。"""
    source = connection.get("source")
    target = connection.get("target")
    if not isinstance(source, dict) or not isinstance(target, dict):
        return False
    source_level = str(source.get("level", "")).strip()
    target_level = str(target.get("level", "")).strip()
    if source_level not in {"layer", "section"}:
        return False
    if target_level != source_level:
        return False
    if int(connection.get("_src_idx", -1)) >= int(connection.get("_dst_idx", -1)):
        return False
    return source_cell.y <= target_cell.y


def _section_is_on_rendered_left_edge(
    endpoint: dict[str, Any],
    cells: list[RenderedCell],
    endpoint_map: dict[tuple[str, ...], str],
    architecture: dict[str, Any],
    tolerance: float = 1.0,
) -> bool:
    """按实际渲染位置判断 section 是否位于所在 layer 的最左侧。"""
    layer_name = str(endpoint.get("layer", "")).strip()
    section_name = str(endpoint.get("section", "")).strip()
    if not layer_name or not section_name:
        return False
    endpoint_cell_id = endpoint_map.get(("section", layer_name, section_name))
    if not endpoint_cell_id:
        return False
    endpoint_cell = cell_by_id(cells, endpoint_cell_id)
    if endpoint_cell is None:
        return False
    endpoint_box = _section_box_for_header(endpoint_cell, cells) or endpoint_cell
    layer_section_lefts: list[float] = []
    for layer in architecture.get("layers") or []:
        if not isinstance(layer, dict):
            continue
        if str(layer.get("name", "")).strip() != layer_name:
            continue
        for section in layer.get("sections") or []:
            if not isinstance(section, dict):
                continue
            title = str(section.get("title", "")).strip()
            section_cell_id = endpoint_map.get(("section", layer_name, title))
            if not section_cell_id:
                continue
            section_cell = cell_by_id(cells, section_cell_id)
            if section_cell is None:
                continue
            section_box = _section_box_for_header(section_cell, cells) or section_cell
            layer_section_lefts.append(section_box.x)
        break
    if not layer_section_lefts:
        return False
    return endpoint_box.x <= min(layer_section_lefts) + tolerance
    return False


def _connection_cell_id(connection: dict[str, Any], index: int) -> str:
    raw_id = str(connection.get("id") or f"c{index + 1}")
    safe_id = re.sub(r"[^0-9A-Za-z_\-]", "_", raw_id).strip("_") or f"c{index + 1}"
    return f"conn_{safe_id}"


def _connection_label(connection: dict[str, Any]) -> str:
    for key in ("label", "note", "relation_type"):
        value = str(connection.get(key, "") or "").strip()
        if value:
            return value[:40]
    return ""
