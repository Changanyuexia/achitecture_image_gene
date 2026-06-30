from __future__ import annotations

import html
import re
from pathlib import Path


NODE_GROUP_RE = re.compile(r'(<g id="node\d+" class="node">.*?</g>)', re.DOTALL)
EDGE_GROUP_RE = re.compile(r'(<g id="edge\d+" class="edge">.*?</g>)', re.DOTALL)
TITLE_RE = re.compile(r"<title>(.*?)</title>", re.DOTALL)
POLYGON_RE = re.compile(r"<polygon\b[^>]*\bpoints=\"([^\"]+)\"", re.DOTALL)
NODE_PATH_RE = re.compile(r"<path\b(?![^>]*\bfill=\"none\")[^>]*\bd=\"([^\"]+)\"", re.DOTALL)
EDGE_POLYGON_RE = re.compile(r'(<polygon\b[^>]*\bpoints=")([^"]+)("[^>]*/>)', re.DOTALL)
PATH_RE = re.compile(r'(<path\b[^>]*\bd=")([^"]+)("[^>]*/>)', re.DOTALL)
TEXT_RE = re.compile(r'(<text\b[^>]*>.*?</text>)', re.DOTALL)
TEXT_CONTENT_RE = re.compile(r"(<text\b[^>]*>)(.*?)(</text>)", re.DOTALL)
ATTR_RE = re.compile(r'(\s{attr}=")([^"]*)(")')
POINT_RE = re.compile(r"(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)")
TERMINAL_SOFT_CENTER_TOLERANCE = 128.0
VERTICAL_EDGE_SNAP_TOLERANCE = 16.0
PORT_EXIT_GAP = 22.0


def postprocess_flowchart_svg_file(path: Path) -> None:
    svg_text = path.read_text(encoding="utf-8")
    path.write_text(postprocess_flowchart_svg(svg_text), encoding="utf-8")


def postprocess_flowchart_svg(svg_text: str) -> str:
    svg_text = _center_terminal_nodes(svg_text)
    polygons = _node_polygons(svg_text)
    top_merge_targets = _top_merge_targets(svg_text)

    def replace_edge(match: re.Match[str]) -> str:
        return _postprocess_edge_group(match.group(1), polygons, top_merge_targets)

    processed = EDGE_GROUP_RE.sub(replace_edge, svg_text)
    processed = _relayout_edge_labels(processed)
    return _expand_svg_canvas_to_content(processed)


def validate_flowchart_svg_geometry(svg_text: str, margin: float = 3.0) -> list[dict[str, object]]:
    """Return edge/node intersection errors for postprocessed flowchart SVG."""
    node_boxes = {
        str(info["id"]): (
            float(info["min_x"]),
            float(info["min_y"]),
            float(info["max_x"]),
            float(info["max_y"]),
        )
        for info in _node_infos(svg_text)
        if info.get("id")
    }
    errors: list[dict[str, object]] = []
    for edge_index, match in enumerate(EDGE_GROUP_RE.finditer(svg_text), start=1):
        group = match.group(1)
        title_match = TITLE_RE.search(group)
        path_match = PATH_RE.search(group)
        if not title_match or not path_match:
            continue
        source_id, source_port, target_id, target_port = _parse_edge_title(title_match.group(1))
        points = _path_points(path_match.group(2))
        errors.extend(
            _endpoint_port_errors(
                edge_index,
                source_id,
                source_port,
                target_id,
                target_port,
                points,
                node_boxes.get(source_id),
            )
        )
        for segment in _segments(points):
            for node_id, box in node_boxes.items():
                if node_id in {source_id, target_id}:
                    continue
                if _segment_crosses_box(segment[0], segment[1], box, margin=margin):
                    errors.append(
                        {
                            "code": "edge_crosses_non_endpoint_node",
                            "edge_index": edge_index,
                            "edge": f"{source_id}->{target_id}",
                            "node": node_id,
                            "segment": [segment[0], segment[1]],
                        }
                    )
    return errors


def _center_terminal_nodes(svg_text: str) -> str:
    node_infos = _node_infos(svg_text)
    if not node_infos:
        return svg_text
    labels = {str(info["label"]) for info in node_infos}
    if not labels.intersection({"开始", "结束"}):
        return svg_text
    non_terminal_infos = [info for info in node_infos if info["label"] not in {"开始", "结束"}]
    reference_infos = non_terminal_infos or node_infos
    min_x = min(float(info["min_x"]) for info in reference_infos)
    max_x = max(float(info["max_x"]) for info in reference_infos)
    center_x = (min_x + max_x) / 2
    node_center_by_id = {
        str(info["id"]): (float(info["min_x"]) + float(info["max_x"])) / 2
        for info in node_infos
        if info.get("id")
    }
    terminal_targets = _terminal_alignment_targets(svg_text, node_infos, node_center_by_id, center_x)

    def replace_node(match: re.Match[str]) -> str:
        group = match.group(1)
        info = _node_info(group)
        if not info or info["label"] not in {"开始", "结束"}:
            return group
        node_center_x = (float(info["min_x"]) + float(info["max_x"])) / 2
        target_x = terminal_targets.get(str(info["id"]), center_x)
        delta_x = target_x - node_center_x
        if abs(delta_x) < 0.01:
            return group
        shifted_box = (
            float(info["min_x"]) + delta_x,
            float(info["min_y"]),
            float(info["max_x"]) + delta_x,
            float(info["max_y"]),
        )
        for other in non_terminal_infos:
            other_box = (
                float(other["min_x"]),
                float(other["min_y"]),
                float(other["max_x"]),
                float(other["max_y"]),
            )
            if _boxes_overlap(shifted_box, other_box, gap=12.0):
                return group
        return _shift_group_x(group, delta_x)

    return NODE_GROUP_RE.sub(replace_node, svg_text)


def _terminal_alignment_targets(
    svg_text: str,
    node_infos: list[dict[str, str | float]],
    node_center_by_id: dict[str, float],
    center_x: float,
) -> dict[str, float]:
    terminal_ids = {
        str(info["id"]): str(info["label"])
        for info in node_infos
        if info.get("id") and info["label"] in {"开始", "结束"}
    }
    neighbor_centers: dict[str, list[float]] = {node_id: [] for node_id in terminal_ids}
    for match in EDGE_GROUP_RE.finditer(svg_text):
        title_match = TITLE_RE.search(match.group(1))
        if not title_match:
            continue
        source_id, _, target_id, _ = _parse_edge_title(title_match.group(1))
        if terminal_ids.get(source_id) == "开始" and target_id in node_center_by_id:
            neighbor_centers[source_id].append(node_center_by_id[target_id])
        if terminal_ids.get(target_id) == "结束" and source_id in node_center_by_id:
            neighbor_centers[target_id].append(node_center_by_id[source_id])

    targets: dict[str, float] = {}
    for node_id, centers in neighbor_centers.items():
        if not centers:
            targets[node_id] = center_x
            continue
        neighbor_center = sum(centers) / len(centers)
        if abs(neighbor_center - center_x) <= TERMINAL_SOFT_CENTER_TOLERANCE:
            targets[node_id] = neighbor_center
        else:
            targets[node_id] = center_x
    return targets


def _node_infos(svg_text: str) -> list[dict[str, str | float]]:
    infos: list[dict[str, str | float]] = []
    for match in NODE_GROUP_RE.finditer(svg_text):
        info = _node_info(match.group(1))
        if info:
            infos.append(info)
    return infos


def _node_info(group: str) -> dict[str, str | float] | None:
    shape_match = POLYGON_RE.search(group) or NODE_PATH_RE.search(group)
    ellipse_match = re.search(
        r"<ellipse\b[^>]*\bcx=\"(-?\d+(?:\.\d+)?)\"[^>]*\bcy=\"(-?\d+(?:\.\d+)?)\"[^>]*\brx=\"(-?\d+(?:\.\d+)?)\"[^>]*\bry=\"(-?\d+(?:\.\d+)?)\"",
        group,
        flags=re.DOTALL,
    )
    if shape_match:
        points = _parse_points(shape_match.group(1))
    elif ellipse_match:
        cx = float(ellipse_match.group(1))
        cy = float(ellipse_match.group(2))
        rx = float(ellipse_match.group(3))
        ry = float(ellipse_match.group(4))
        points = [(cx - rx, cy - ry), (cx + rx, cy + ry)]
    else:
        return None
    if not points:
        return None
    title_match = TITLE_RE.search(group)
    label = "".join(_text_content(text) for text in TEXT_RE.findall(group))
    return {
        "id": html.unescape(title_match.group(1)) if title_match else "",
        "label": label,
        "min_x": min(point[0] for point in points),
        "min_y": min(point[1] for point in points),
        "max_x": max(point[0] for point in points),
        "max_y": max(point[1] for point in points),
    }


def _shift_group_x(group: str, delta_x: float) -> str:
    def shift_points(match: re.Match[str]) -> str:
        return f'{match.group(1)}{_shift_points_x(match.group(2), delta_x)}{match.group(3)}'

    def shift_x_attr(match: re.Match[str]) -> str:
        return f'{match.group(1)}{_fmt(float(match.group(2)) + delta_x)}{match.group(3)}'

    shifted = re.sub(r'(\bpoints=")([^"]+)(")', shift_points, group)
    shifted = re.sub(r'(\bd=")([^"]+)(")', shift_points, shifted)
    shifted = re.sub(r'(\sx=")(-?\d+(?:\.\d+)?)(")', shift_x_attr, shifted)
    return re.sub(r'(\scx=")(-?\d+(?:\.\d+)?)(")', shift_x_attr, shifted)


def _shift_points_x(value: str, delta_x: float) -> str:
    def replace(match: re.Match[str]) -> str:
        x = float(match.group(1)) + delta_x
        return f"{_fmt(x)},{match.group(2)}"

    return POINT_RE.sub(replace, value)


def _node_polygons(svg_text: str) -> dict[str, list[tuple[float, float]]]:
    polygons: dict[str, list[tuple[float, float]]] = {}
    for match in NODE_GROUP_RE.finditer(svg_text):
        group = match.group(1)
        title_match = TITLE_RE.search(group)
        if not title_match:
            continue
        shape_match = POLYGON_RE.search(group) or NODE_PATH_RE.search(group)
        if not shape_match:
            info = _node_info(group)
            if not info:
                continue
            points = [
                (float(info["min_x"]), float(info["min_y"])),
                (float(info["max_x"]), float(info["min_y"])),
                (float(info["max_x"]), float(info["max_y"])),
                (float(info["min_x"]), float(info["max_y"])),
            ]
        else:
            points = _parse_points(shape_match.group(1))
        if points:
            polygons[html.unescape(title_match.group(1))] = points
    return polygons


def _top_merge_targets(svg_text: str) -> set[str]:
    incoming_counts: dict[str, int] = {}
    for match in EDGE_GROUP_RE.finditer(svg_text):
        title_match = TITLE_RE.search(match.group(1))
        if not title_match:
            continue
        _, _, target_id, target_port = _parse_edge_title(title_match.group(1))
        if target_port == "n":
            incoming_counts[target_id] = incoming_counts.get(target_id, 0) + 1
    return {target_id for target_id, count in incoming_counts.items() if count >= 2}


def _postprocess_edge_group(
    group: str,
    polygons: dict[str, list[tuple[float, float]]],
    top_merge_targets: set[str],
) -> str:
    title_match = TITLE_RE.search(group)
    path_match = PATH_RE.search(group)
    if not title_match or not path_match:
        return group
    source_id, source_port, target_id, target_port = _parse_edge_title(title_match.group(1))
    path_d = path_match.group(2)
    anchored_path_d, arrow_points = _anchor_path(
        path_d,
        polygons.get(source_id),
        source_port,
        polygons.get(target_id),
        target_port,
        target_id in top_merge_targets,
        _obstacle_boxes(polygons, {source_id, target_id}),
    )
    group = group[: path_match.start(2)] + anchored_path_d + group[path_match.end(2) :]
    if arrow_points is not None:
        group = _replace_edge_arrow(group, arrow_points)
    return _tighten_edge_label(group, source_port, target_port)


def _parse_edge_title(title: str) -> tuple[str, str, str, str]:
    clean_title = html.unescape(title)
    if "->" not in clean_title:
        return "", "", "", ""
    raw_source, raw_target = clean_title.split("->", 1)
    source_id, source_port = _split_port(raw_source)
    target_id, target_port = _split_port(raw_target)
    return source_id, source_port, target_id, target_port


def _split_port(value: str) -> tuple[str, str]:
    if ":" not in value:
        return value, ""
    node_id, port = value.rsplit(":", 1)
    return node_id, port


def _anchor_path(
    path_d: str,
    source_polygon: list[tuple[float, float]] | None,
    source_port: str,
    target_polygon: list[tuple[float, float]] | None,
    target_port: str,
    use_end_merge_junction: bool = False,
    obstacles: list[tuple[float, float, float, float]] | None = None,
) -> tuple[str, list[tuple[float, float]] | None]:
    if (
        source_polygon is None
        or target_polygon is None
        or source_port not in {"n", "s", "e", "w"}
        or target_port not in {"n", "s", "e", "w"}
    ):
        return path_d, None
    source_point = _port_point(source_polygon, source_port)
    target_point = _edge_target_point(source_point, source_port, target_polygon, target_port)
    path_end, arrow_points = _arrow_for_target(target_point, target_port)
    source_guard_box = _polygon_box(source_polygon, margin=3.0)
    route = _orthogonal_route(source_point, path_end, source_port, target_port, use_end_merge_junction)
    route = _ensure_source_exit_stub(route, source_point, path_end, source_port, target_port, use_end_merge_junction)
    route = _avoid_obstacles(route, source_point, path_end, source_port, target_port, obstacles or [], source_guard_box)
    if obstacles and (_route_crosses_obstacle(route, obstacles) or _route_reenters_box(route, source_guard_box)):
        route, arrow_points = _least_blocked_port_route(
            source_polygon,
            source_port,
            target_polygon,
            target_port,
            use_end_merge_junction,
            obstacles,
            source_guard_box,
        )
    return _points_to_path(route), arrow_points


def _least_blocked_port_route(
    source_polygon: list[tuple[float, float]],
    source_port: str,
    target_polygon: list[tuple[float, float]],
    target_port: str,
    use_end_merge_junction: bool,
    obstacles: list[tuple[float, float, float, float]],
    source_guard_box: tuple[float, float, float, float],
) -> tuple[list[tuple[float, float]], list[tuple[float, float]] | None]:
    source_ports = [source_port] + [port for port in ("n", "s", "e", "w") if port != source_port]
    target_ports = [target_port] + [port for port in ("n", "s", "e", "w") if port != target_port]
    best_route: list[tuple[float, float]] | None = None
    best_arrow: list[tuple[float, float]] | None = None
    best_cost = float("inf")
    for candidate_source_port in source_ports:
        source_point = _port_point(source_polygon, candidate_source_port)
        for candidate_target_port in target_ports:
            target_point = _edge_target_point(source_point, candidate_source_port, target_polygon, candidate_target_port)
            path_end, arrow_points = _arrow_for_target(target_point, candidate_target_port)
            route = _orthogonal_route(
                source_point,
                path_end,
                candidate_source_port,
                candidate_target_port,
                use_end_merge_junction,
            )
            route = _ensure_source_exit_stub(
                route,
                source_point,
                path_end,
                candidate_source_port,
                candidate_target_port,
                use_end_merge_junction,
            )
            route = _avoid_obstacles(
                route,
                source_point,
                path_end,
                candidate_source_port,
                candidate_target_port,
                obstacles,
                source_guard_box,
            )
            cost = _route_cost(route, obstacles, source_guard_box)
            if candidate_source_port != source_port:
                cost += 35.0
            if candidate_target_port != target_port:
                cost += 20.0
            if cost < best_cost:
                best_cost = cost
                best_route = route
                best_arrow = arrow_points
    return best_route or [], best_arrow


def _obstacle_boxes(
    polygons: dict[str, list[tuple[float, float]]],
    excluded_ids: set[str],
    margin: float = 12.0,
) -> list[tuple[float, float, float, float]]:
    boxes = []
    for node_id, points in polygons.items():
        if node_id in excluded_ids or not points:
            continue
        boxes.append((
            min(point[0] for point in points) - margin,
            min(point[1] for point in points) - margin,
            max(point[0] for point in points) + margin,
            max(point[1] for point in points) + margin,
        ))
    return boxes


def _polygon_box(points: list[tuple[float, float]], margin: float = 0.0) -> tuple[float, float, float, float]:
    return (
        min(point[0] for point in points) + margin,
        min(point[1] for point in points) + margin,
        max(point[0] for point in points) - margin,
        max(point[1] for point in points) - margin,
    )


def _avoid_obstacles(
    route: list[tuple[float, float]],
    start: tuple[float, float],
    end: tuple[float, float],
    source_port: str,
    target_port: str,
    obstacles: list[tuple[float, float, float, float]],
    source_guard_box: tuple[float, float, float, float] | None = None,
) -> list[tuple[float, float]]:
    source_reentry = source_guard_box is not None and _route_reenters_box(route, source_guard_box)
    if (not obstacles or not _route_crosses_obstacle(route, obstacles)) and not source_reentry:
        return route
    if not obstacles:
        return route

    candidates = [route]
    min_x = min(box[0] for box in obstacles)
    max_x = max(box[2] for box in obstacles)
    min_y = min(box[1] for box in obstacles)
    max_y = max(box[3] for box in obstacles)
    side_gap = 42.0
    exit_gap = 22.0
    verticalish = source_port in {"n", "s"} or target_port in {"n", "s"}

    start_direction = _port_direction(source_port)
    target_direction = _port_direction(target_port)
    source_stub = (start[0] + start_direction[0] * exit_gap, start[1] + start_direction[1] * exit_gap)
    target_stub = (end[0] + target_direction[0] * exit_gap, end[1] + target_direction[1] * exit_gap)

    if verticalish:
        candidates.append(_dedupe_points([start, source_stub, (source_stub[0], target_stub[1]), target_stub, end]))
        lane_xs = [min_x - side_gap, max_x + side_gap]
        if source_port == "e":
            lane_xs = [max(max_x + side_gap, source_stub[0] + side_gap)]
        elif source_port == "w":
            lane_xs = [min(min_x - side_gap, source_stub[0] - side_gap)]
        for lane_x in lane_xs:
            candidates.append(_dedupe_points([start, source_stub, (lane_x, source_stub[1]), (lane_x, target_stub[1]), target_stub, end]))
    else:
        candidates.append(_dedupe_points([start, source_stub, (target_stub[0], source_stub[1]), target_stub, end]))
        lane_ys = [min_y - side_gap, max_y + side_gap]
        if source_port == "s":
            lane_ys = [max(max_y + side_gap, source_stub[1] + side_gap)]
        elif source_port == "n":
            lane_ys = [min(min_y - side_gap, source_stub[1] - side_gap)]
        for lane_y in lane_ys:
            candidates.append(_dedupe_points([start, source_stub, (source_stub[0], lane_y), (target_stub[0], lane_y), target_stub, end]))

    best = min(candidates, key=lambda candidate: _route_cost(candidate, obstacles, source_guard_box))
    return best


def _ensure_source_exit_stub(
    route: list[tuple[float, float]],
    start: tuple[float, float],
    end: tuple[float, float],
    source_port: str,
    target_port: str,
    use_end_merge_junction: bool,
) -> list[tuple[float, float]]:
    if len(route) < 2 or source_port not in {"n", "s", "e", "w"}:
        return route
    direction = _port_direction(source_port)
    first = route[1]
    first_vector = (first[0] - start[0], first[1] - start[1])
    outward_distance = first_vector[0] * direction[0] + first_vector[1] * direction[1]
    if outward_distance >= PORT_EXIT_GAP - 0.01:
        return route

    stub = (start[0] + direction[0] * PORT_EXIT_GAP, start[1] + direction[1] * PORT_EXIT_GAP)
    tail = _orthogonal_route(stub, end, source_port, target_port, use_end_merge_junction)
    return _dedupe_points([start, stub, *tail[1:]])


def _port_direction(port: str) -> tuple[float, float]:
    if port == "n":
        return (0.0, -1.0)
    if port == "s":
        return (0.0, 1.0)
    if port == "w":
        return (-1.0, 0.0)
    if port == "e":
        return (1.0, 0.0)
    return (0.0, 0.0)


def _route_cost(
    route: list[tuple[float, float]],
    obstacles: list[tuple[float, float, float, float]],
    source_guard_box: tuple[float, float, float, float] | None = None,
) -> float:
    crossings = sum(
        1
        for segment in _segments(route)
        for box in obstacles
        if _segment_crosses_box(segment[0], segment[1], box, margin=0.0)
    )
    length = sum(abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in _segments(route))
    bends = max(0, len(route) - 2)
    source_reentry = 1 if source_guard_box is not None and _route_reenters_box(route, source_guard_box) else 0
    return source_reentry * 2_000_000.0 + crossings * 1_000_000.0 + bends * 25.0 + length


def _route_crosses_obstacle(
    route: list[tuple[float, float]],
    obstacles: list[tuple[float, float, float, float]],
) -> bool:
    return any(
        _segment_crosses_box(segment[0], segment[1], box, margin=0.0)
        for segment in _segments(route)
        for box in obstacles
    )


def _route_reenters_box(route: list[tuple[float, float]], box: tuple[float, float, float, float]) -> bool:
    return any(_segment_crosses_box(segment[0], segment[1], box, margin=0.0) for segment in _segments(route))


def _port_point(points: list[tuple[float, float]], port: str) -> tuple[float, float]:
    tolerance = 0.01
    if port == "n":
        edge = min(point[1] for point in points)
        candidates = [point for point in points if abs(point[1] - edge) <= tolerance]
    elif port == "s":
        edge = max(point[1] for point in points)
        candidates = [point for point in points if abs(point[1] - edge) <= tolerance]
    elif port == "w":
        edge = min(point[0] for point in points)
        candidates = [point for point in points if abs(point[0] - edge) <= tolerance]
    else:
        edge = max(point[0] for point in points)
        candidates = [point for point in points if abs(point[0] - edge) <= tolerance]
    return (
        sum(point[0] for point in candidates) / len(candidates),
        sum(point[1] for point in candidates) / len(candidates),
    )


def _edge_target_point(
    source_point: tuple[float, float],
    source_port: str,
    target_polygon: list[tuple[float, float]],
    target_port: str,
) -> tuple[float, float]:
    if source_port == "s" and target_port == "n":
        snapped = _vertical_snap_point(source_point, target_polygon, target_port)
        if snapped is not None:
            return snapped
    return _port_point(target_polygon, target_port)


def _vertical_snap_point(
    source_point: tuple[float, float],
    target_polygon: list[tuple[float, float]],
    target_port: str,
) -> tuple[float, float] | None:
    edge_y, min_x, max_x, edge_point_count = _horizontal_edge_span(target_polygon, target_port)
    if edge_point_count != 2:
        return None
    center_x = (min_x + max_x) / 2
    source_x = source_point[0]
    if min_x <= source_x <= max_x and abs(source_x - center_x) <= VERTICAL_EDGE_SNAP_TOLERANCE:
        return source_x, edge_y
    return None


def _horizontal_edge_span(points: list[tuple[float, float]], port: str) -> tuple[float, float, float, int]:
    tolerance = 0.01
    edge_y = min(point[1] for point in points) if port == "n" else max(point[1] for point in points)
    candidates = [point for point in points if abs(point[1] - edge_y) <= tolerance]
    unique_x = {_fmt(point[0]) for point in candidates}
    return edge_y, min(point[0] for point in candidates), max(point[0] for point in candidates), len(unique_x)


def _orthogonal_route(
    start: tuple[float, float],
    end: tuple[float, float],
    source_port: str,
    target_port: str,
    use_end_merge_junction: bool = False,
) -> list[tuple[float, float]]:
    if use_end_merge_junction and target_port == "n":
        merge_y = end[1] - 44.0
        return _dedupe_points([start, (start[0], merge_y), (end[0], merge_y), end])
    if _almost_equal(start[0], end[0]) or _almost_equal(start[1], end[1]):
        return _dedupe_points([start, end])
    if source_port in {"e", "w"} and target_port in {"n", "s"}:
        if source_port == "e":
            lane_x = end[0] if end[0] > start[0] + 0.01 else max(start[0] + 56.0, end[0] + 56.0)
        else:
            lane_x = end[0] if end[0] < start[0] - 0.01 else min(start[0] - 56.0, end[0] - 56.0)
        return _dedupe_points([start, (lane_x, start[1]), (lane_x, end[1]), end])
    if source_port in {"n", "s"} and target_port in {"w", "e"}:
        return _dedupe_points([start, (start[0], end[1]), end])
    if source_port in {"e", "w"} and target_port in {"e", "w"}:
        lane_x = max(start[0], end[0]) + 56.0 if source_port == "e" else min(start[0], end[0]) - 56.0
        return _dedupe_points([start, (lane_x, start[1]), (lane_x, end[1]), end])
    middle_y = _spaced_middle_y(start[1], end[1])
    return _dedupe_points([start, (start[0], middle_y), (end[0], middle_y), end])


def _dedupe_points(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    deduped: list[tuple[float, float]] = []
    for point in points:
        if deduped and _almost_equal(deduped[-1][0], point[0]) and _almost_equal(deduped[-1][1], point[1]):
            continue
        deduped.append(point)
    return deduped


def _spaced_middle_y(start_y: float, end_y: float) -> float:
    gap = end_y - start_y
    if abs(gap) < 0.01:
        return start_y
    direction = 1.0 if gap > 0 else -1.0
    distance = abs(gap)
    if distance <= 72.0:
        offset = max(distance * 0.68, min(distance - 18.0, 36.0))
    else:
        offset = min(max(distance * 0.58, 56.0), distance - 28.0)
    return start_y + direction * max(12.0, offset)


def _points_to_path(points: list[tuple[float, float]]) -> str:
    if not points:
        return ""
    head, *tail = points
    return f"M{_fmt(head[0])},{_fmt(head[1])}" + "".join(f"L{_fmt(x)},{_fmt(y)}" for x, y in tail)


def _expand_svg_canvas_to_content(svg_text: str) -> str:
    graph_polygon_match = re.search(
        r'(<polygon\b[^>]*\bfill="white"\s+stroke="none"\s+points=")([^"]+)("[^>]*/>)',
        svg_text,
        flags=re.DOTALL,
    )
    transform_match = re.search(
        r'(<g id="graph0" class="graph" transform="scale\(1 1\) rotate\(0\) translate\()'
        r'(-?\d+(?:\.\d+)?) (-?\d+(?:\.\d+)?)'
        r'(\)">)',
        svg_text,
    )
    svg_match = re.search(
        r'(<svg\b[^>]*\bwidth=")(\d+(?:\.\d+)?)pt("\s+height=")(\d+(?:\.\d+)?)pt("\s*\n\s*viewBox=")'
        r'(-?\d+(?:\.\d+)?) (-?\d+(?:\.\d+)?) (\d+(?:\.\d+)?) (\d+(?:\.\d+)?)(")',
        svg_text,
    )
    if not graph_polygon_match or not transform_match or not svg_match:
        return svg_text

    graph_polygon_points = _parse_points(graph_polygon_match.group(2))
    content_points = _content_points(svg_text)
    if not graph_polygon_points or not content_points:
        return svg_text

    margin = 21.6
    current_min_x = min(point[0] for point in graph_polygon_points)
    current_max_x = max(point[0] for point in graph_polygon_points)
    current_min_y = min(point[1] for point in graph_polygon_points)
    current_max_y = max(point[1] for point in graph_polygon_points)
    content_min_x = min(point[0] for point in content_points)
    content_max_x = max(point[0] for point in content_points)
    content_min_y = min(point[1] for point in content_points)
    content_max_y = max(point[1] for point in content_points)

    new_min_x = min(current_min_x, content_min_x - margin)
    new_max_x = max(current_max_x, content_max_x + margin)
    new_min_y = min(current_min_y, content_min_y - margin)
    new_max_y = max(current_max_y, content_max_y + margin)
    if (
        _almost_equal(new_min_x, current_min_x)
        and _almost_equal(new_max_x, current_max_x)
        and _almost_equal(new_min_y, current_min_y)
        and _almost_equal(new_max_y, current_max_y)
    ):
        return svg_text

    new_width = new_max_x - new_min_x
    new_height = new_max_y - new_min_y
    new_translate_x = -new_min_x
    new_translate_y = -new_min_y
    new_graph_points = " ".join(
        [
            f"{_fmt(new_min_x)},{_fmt(new_max_y)}",
            f"{_fmt(new_min_x)},{_fmt(new_min_y)}",
            f"{_fmt(new_max_x)},{_fmt(new_min_y)}",
            f"{_fmt(new_max_x)},{_fmt(new_max_y)}",
            f"{_fmt(new_min_x)},{_fmt(new_max_y)}",
        ]
    )

    svg_text = (
        svg_text[: graph_polygon_match.start(2)]
        + new_graph_points
        + svg_text[graph_polygon_match.end(2) :]
    )
    svg_text = (
        svg_text[: transform_match.start()]
        + f'{transform_match.group(1)}{_fmt(new_translate_x)} {_fmt(new_translate_y)}{transform_match.group(4)}'
        + svg_text[transform_match.end() :]
    )
    return (
        svg_text[: svg_match.start()]
        + f'{svg_match.group(1)}{_fmt(new_width)}pt{svg_match.group(3)}{_fmt(new_height)}pt'
        + f'{svg_match.group(5)}0.00 0.00 {_fmt(new_width)} {_fmt(new_height)}{svg_match.group(10)}'
        + svg_text[svg_match.end() :]
    )


def _content_points(svg_text: str) -> list[tuple[float, float]]:
    svg_text = re.sub(
        r'<polygon\b[^>]*\bfill="white"\s+stroke="none"\s+points="[^"]+"[^>]*/>',
        "",
        svg_text,
        flags=re.DOTALL,
    )
    points: list[tuple[float, float]] = []
    for match in re.finditer(r'\b(?:points|d)="([^"]+)"', svg_text):
        points.extend(_parse_points(match.group(1)))
    return points


def _arrow_for_target(
    target_point: tuple[float, float],
    target_port: str,
) -> tuple[tuple[float, float], list[tuple[float, float]]]:
    x, y = target_point
    if target_port == "n":
        path_end = (x, y - 8.0)
        return path_end, [(x + 2.8, path_end[1]), (x, y), (x - 2.8, path_end[1])]
    if target_port == "s":
        path_end = (x, y + 8.0)
        return path_end, [(x - 2.8, path_end[1]), (x, y), (x + 2.8, path_end[1])]
    if target_port == "w":
        path_end = (x - 8.0, y)
        return path_end, [(path_end[0], y - 2.8), (x, y), (path_end[0], y + 2.8)]
    path_end = (x + 8.0, y)
    return path_end, [(path_end[0], y + 2.8), (x, y), (path_end[0], y - 2.8)]


def _replace_edge_arrow(group: str, arrow_points: list[tuple[float, float]]) -> str:
    def replace(match: re.Match[str]) -> str:
        shifted = " ".join(f"{_fmt(x)},{_fmt(y)}" for x, y in arrow_points)
        return f"{match.group(1)}{shifted}{match.group(3)}"

    return EDGE_POLYGON_RE.sub(replace, group, count=1)


def _tighten_edge_label(group: str, source_port: str, target_port: str) -> str:
    texts = TEXT_RE.findall(group)
    if len(texts) == 1:
        return _position_horizontal_edge_label(group, texts[0])
    if len(texts) < 2:
        return group
    path_match = PATH_RE.search(group)
    if not path_match:
        return group
    horizontal_segment = _longest_horizontal_segment(path_match.group(2))
    if (
        horizontal_segment is not None
        and abs(horizontal_segment[1] - horizontal_segment[0]) >= 24.0
        and not (source_port in {"e", "w"} and target_port in {"n", "s"})
    ):
        return _position_joined_horizontal_edge_label(group, texts, horizontal_segment)
    vertical_segment = _longest_vertical_segment(path_match.group(2))
    if vertical_segment is None:
        return group
    line_x, start_y, end_y = vertical_segment
    spacing = 8.0
    center_y = (start_y + end_y) / 2
    if source_port == "s" and target_port == "n" and horizontal_segment is None and len(texts) <= 3:
        center_y = (center_y + end_y) / 2
    label_x = _vertical_label_x(line_x, source_port)
    label_anchor = _vertical_label_anchor(label_x, line_x)
    if len(texts) > 1:
        label = "".join(_text_content(text) for text in texts)
        updated_text = _set_text_content(texts[0], label)
        updated_text = _set_text_position(updated_text, label_x, center_y, font_size="10.00", anchor=label_anchor)
        replaced = False

        def replace(match: re.Match[str]) -> str:
            nonlocal replaced
            if replaced:
                return ""
            replaced = True
            return updated_text

        return TEXT_RE.sub(replace, group)
    first_y = center_y - spacing * (len(texts) - 1) / 2
    updated_texts = [
        _set_text_position(text, label_x, first_y + index * spacing, anchor=label_anchor)
        for index, text in enumerate(texts)
    ]
    text_iter = iter(updated_texts)
    return TEXT_RE.sub(lambda _match: next(text_iter), group)


def _vertical_label_x(line_x: float, source_port: str) -> float:
    if source_port == "w":
        return line_x - 10.0
    if source_port == "e":
        return line_x + 10.0
    return line_x - 10.0


def _vertical_label_anchor(label_x: float, line_x: float) -> str:
    return "end" if label_x < line_x else "start"


def _position_horizontal_edge_label(group: str, text: str) -> str:
    path_match = PATH_RE.search(group)
    if not path_match:
        return group
    _, source_port, _, target_port = _parse_edge_title(TITLE_RE.search(group).group(1) if TITLE_RE.search(group) else "")
    if source_port in {"e", "w"} and target_port in {"n", "s"}:
        vertical_segment = _longest_vertical_segment(path_match.group(2))
        if vertical_segment is not None:
            line_x, start_y, end_y = vertical_segment
            label_x = _vertical_label_x(line_x, source_port)
            updated_text = _set_text_position(
                text,
                label_x,
                (start_y + end_y) / 2,
                font_size="10.00",
                anchor=_vertical_label_anchor(label_x, line_x),
            )
            return TEXT_RE.sub(lambda _match: updated_text, group, count=1)
    horizontal_segment = _longest_horizontal_segment(path_match.group(2))
    if horizontal_segment is None:
        vertical_segment = _longest_vertical_segment(path_match.group(2))
        if vertical_segment is None:
            return group
        line_x, start_y, end_y = vertical_segment
        label_x = _vertical_label_x(line_x, source_port)
        updated_text = _set_text_position(
            text,
            label_x,
            (start_y + end_y) / 2,
            font_size="10.00",
            anchor=_vertical_label_anchor(label_x, line_x),
        )
        return TEXT_RE.sub(lambda _match: updated_text, group, count=1)
    start_x, end_x, line_y = horizontal_segment
    updated_text = _set_text_position(text, (start_x + end_x) / 2, line_y - 8.0, font_size="10.00")
    return TEXT_RE.sub(lambda _match: updated_text, group, count=1)


def _position_joined_horizontal_edge_label(
    group: str,
    texts: list[str],
    horizontal_segment: tuple[float, float, float],
) -> str:
    start_x, end_x, line_y = horizontal_segment
    label = "".join(_text_content(text) for text in texts)
    updated_text = _set_text_content(texts[0], label)
    updated_text = _set_text_position(updated_text, (start_x + end_x) / 2, line_y - 8.0, font_size="10.00")
    replaced = False

    def replace(match: re.Match[str]) -> str:
        nonlocal replaced
        if replaced:
            return ""
        replaced = True
        return updated_text

    return TEXT_RE.sub(replace, group)


def _text_content(text: str) -> str:
    match = TEXT_CONTENT_RE.search(text)
    return html.unescape(match.group(2)) if match else ""


def _set_text_content(text: str, value: str) -> str:
    return TEXT_CONTENT_RE.sub(lambda match: f"{match.group(1)}{html.escape(value)}{match.group(3)}", text, count=1)


def _longest_vertical_segment(path_d: str) -> tuple[float, float, float] | None:
    points = [(float(x), float(y)) for x, y in POINT_RE.findall(path_d)]
    best: tuple[float, float, float] | None = None
    best_length = 0.0
    for first, second in zip(points, points[1:]):
        if not _almost_equal(first[0], second[0]):
            continue
        length = abs(first[1] - second[1])
        if length <= best_length:
            continue
        best_length = length
        best = (first[0], first[1], second[1])
    return best


def _longest_horizontal_segment(path_d: str) -> tuple[float, float, float] | None:
    points = [(float(x), float(y)) for x, y in POINT_RE.findall(path_d)]
    best: tuple[float, float, float] | None = None
    best_length = 0.0
    for first, second in zip(points, points[1:]):
        if not _almost_equal(first[1], second[1]):
            continue
        length = abs(first[0] - second[0])
        if length <= best_length:
            continue
        best_length = length
        best = (first[0], second[0], first[1])
    return best


def _set_text_position(text: str, x: float, y: float, font_size: str = "7.00", anchor: str | None = None) -> str:
    updated = _replace_attr(text, "x", _fmt(x))
    updated = _replace_attr(updated, "y", _fmt(y))
    updated = _replace_attr(updated, "font-size", font_size)
    if anchor is not None:
        updated = _replace_attr(updated, "text-anchor", anchor)
    return updated


def _relayout_edge_labels(svg_text: str) -> str:
    node_boxes = _node_boxes(svg_text)
    edge_segments_by_index = []
    edge_groups = EDGE_GROUP_RE.findall(svg_text)
    for group in edge_groups:
        path_match = PATH_RE.search(group)
        points = _path_points(path_match.group(2)) if path_match else []
        edge_segments_by_index.append(_segments(points))

    placed_label_boxes: list[tuple[float, float, float, float]] = []
    edge_index = -1

    def replace_edge(match: re.Match[str]) -> str:
        nonlocal edge_index
        edge_index += 1
        group = match.group(1)
        path_match = PATH_RE.search(group)
        texts = TEXT_RE.findall(group)
        if not path_match or len(texts) != 1:
            return group
        label = _text_content(texts[0])
        if not label:
            return group
        points = _path_points(path_match.group(2))
        if len(points) < 2:
            return group
        current = _text_position(texts[0])
        font_size = current[2] if current else 10.0
        all_segments = [
            segment
            for segments in edge_segments_by_index
            for segment in segments
        ]
        candidates = _label_candidates(points, label, font_size)
        if current:
            candidates.append((current[0], current[1], current[3]))
        best = min(
            candidates,
            key=lambda item: _label_candidate_cost(
                label,
                font_size,
                item,
                node_boxes,
                all_segments,
                placed_label_boxes,
                current,
            ),
        )
        box = _text_box(label, best[0], best[1], font_size, best[2])
        placed_label_boxes.append(box)
        updated = _set_text_position(texts[0], best[0], best[1], font_size=f"{font_size:.2f}", anchor=best[2])
        return TEXT_RE.sub(lambda _match: updated, group, count=1)

    return EDGE_GROUP_RE.sub(replace_edge, svg_text)


def _node_boxes(svg_text: str) -> list[tuple[float, float, float, float]]:
    boxes = []
    for info in _node_infos(svg_text):
        boxes.append((float(info["min_x"]), float(info["min_y"]), float(info["max_x"]), float(info["max_y"])))
    return boxes


def _path_points(path_d: str) -> list[tuple[float, float]]:
    return [(float(x), float(y)) for x, y in POINT_RE.findall(path_d)]


def _segments(points: list[tuple[float, float]]) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    return [(a, b) for a, b in zip(points, points[1:]) if not _almost_equal(a[0], b[0]) or not _almost_equal(a[1], b[1])]


def _endpoint_port_errors(
    edge_index: int,
    source_id: str,
    source_port: str,
    target_id: str,
    target_port: str,
    points: list[tuple[float, float]],
    source_box: tuple[float, float, float, float] | None,
) -> list[dict[str, object]]:
    if len(points) < 2:
        return []
    errors: list[dict[str, object]] = []
    if source_port in {"n", "s", "e", "w"} and _port_backtracks(points[0], points[1], source_port):
        errors.append(
            {
                "code": "source_port_backtracks_through_node",
                "edge_index": edge_index,
                "edge": f"{source_id}:{source_port}->{target_id}:{target_port}",
                "segment": [points[0], points[1]],
            }
        )
    if source_box is not None:
        for segment in _segments(points):
            if _segment_crosses_box(segment[0], segment[1], source_box, margin=3.0):
                errors.append(
                    {
                        "code": "source_endpoint_line_reenters_node",
                        "edge_index": edge_index,
                        "edge": f"{source_id}:{source_port}->{target_id}:{target_port}",
                        "node": source_id,
                        "segment": [segment[0], segment[1]],
                    }
                )
                break
    return errors


def _port_backtracks(
    start: tuple[float, float],
    next_point: tuple[float, float],
    port: str,
) -> bool:
    direction = _port_direction(port)
    vector = (next_point[0] - start[0], next_point[1] - start[1])
    return vector[0] * direction[0] + vector[1] * direction[1] < -0.01


def _text_position(text: str) -> tuple[float, float, float, str] | None:
    x_match = re.search(r'\sx="(-?\d+(?:\.\d+)?)"', text)
    y_match = re.search(r'\sy="(-?\d+(?:\.\d+)?)"', text)
    if not x_match or not y_match:
        return None
    font_match = re.search(r'\sfont-size="(-?\d+(?:\.\d+)?)"', text)
    anchor_match = re.search(r'\stext-anchor="([^"]+)"', text)
    return (
        float(x_match.group(1)),
        float(y_match.group(1)),
        float(font_match.group(1)) if font_match else 10.0,
        anchor_match.group(1) if anchor_match else "middle",
    )


def _label_candidates(points: list[tuple[float, float]], label: str, font_size: float) -> list[tuple[float, float, str]]:
    candidates: list[tuple[float, float, str]] = []
    segments = sorted(_segments(points), key=lambda seg: abs(seg[1][0] - seg[0][0]) + abs(seg[1][1] - seg[0][1]), reverse=True)
    for start, end in segments:
        x1, y1 = start
        x2, y2 = end
        if _almost_equal(y1, y2):
            lo, hi = sorted((x1, x2))
            for ratio in (0.5, 0.32, 0.68):
                x = lo + (hi - lo) * ratio
                candidates.append((x, y1 - font_size * 1.35, "middle"))
                candidates.append((x, y1 + font_size * 1.85, "middle"))
        elif _almost_equal(x1, x2):
            lo, hi = sorted((y1, y2))
            for ratio in (0.5, 0.35, 0.65):
                y = lo + (hi - lo) * ratio
                candidates.append((x1 - 12.0, y, "end"))
                candidates.append((x1 + 12.0, y, "start"))
    if not candidates:
        first, last = points[0], points[-1]
        candidates.append(((first[0] + last[0]) / 2, (first[1] + last[1]) / 2 - font_size * 1.35, "middle"))
    return candidates


def _label_candidate_cost(
    label: str,
    font_size: float,
    candidate: tuple[float, float, str],
    node_boxes: list[tuple[float, float, float, float]],
    edge_segments: list[tuple[tuple[float, float], tuple[float, float]]],
    placed_label_boxes: list[tuple[float, float, float, float]],
    current: tuple[float, float, float, str] | None,
) -> float:
    box = _text_box(label, candidate[0], candidate[1], font_size, candidate[2])
    cost = 0.0
    if current:
        cost += abs(candidate[0] - current[0]) * 0.04 + abs(candidate[1] - current[1]) * 0.04
    for node_box in node_boxes:
        if _boxes_overlap(box, node_box, gap=3.0):
            cost += 100000.0 + _box_overlap_area(box, node_box)
    for label_box in placed_label_boxes:
        if _boxes_overlap(box, label_box, gap=3.0):
            cost += 50000.0 + _box_overlap_area(box, label_box)
    for segment in edge_segments:
        if _segment_crosses_box(segment[0], segment[1], box, margin=2.0):
            cost += 25000.0
    return cost


def _text_box(label: str, x: float, baseline_y: float, font_size: float, anchor: str) -> tuple[float, float, float, float]:
    width = _estimated_text_width(label, font_size)
    if anchor == "end":
        left = x - width
    elif anchor == "middle":
        left = x - width / 2
    else:
        left = x
    top = baseline_y - font_size * 0.88
    return (left, top, left + width, top + font_size * 1.18)


def _estimated_text_width(label: str, font_size: float) -> float:
    width = 0.0
    for char in label:
        if char.isspace():
            width += font_size * 0.33
        elif ord(char) < 128:
            width += font_size * 0.56
        else:
            width += font_size * 0.92
    return width


def _boxes_overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float], gap: float = 0.0) -> bool:
    return not (a[2] + gap <= b[0] or b[2] + gap <= a[0] or a[3] + gap <= b[1] or b[3] + gap <= a[1])


def _box_overlap_area(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    return max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))


def _segment_crosses_box(
    start: tuple[float, float],
    end: tuple[float, float],
    box: tuple[float, float, float, float],
    margin: float = 0.0,
) -> bool:
    left, top, right, bottom = box
    left += margin
    top += margin
    right -= margin
    bottom -= margin
    if right <= left or bottom <= top:
        return False
    x1, y1 = start
    x2, y2 = end
    if _almost_equal(x1, x2):
        lo, hi = sorted((y1, y2))
        return left <= x1 <= right and max(lo, top) <= min(hi, bottom)
    if _almost_equal(y1, y2):
        lo, hi = sorted((x1, x2))
        return top <= y1 <= bottom and max(lo, left) <= min(hi, right)
    return False


def _replace_attr(text: str, attr: str, value: str) -> str:
    return re.sub(ATTR_RE.pattern.format(attr=re.escape(attr)), rf"\g<1>{value}\g<3>", text, count=1)


def _parse_points(value: str) -> list[tuple[float, float]]:
    points = [(float(x), float(y)) for x, y in POINT_RE.findall(value)]
    if len(points) > 1 and _almost_equal(points[0][0], points[-1][0]) and _almost_equal(points[0][1], points[-1][1]):
        return points[:-1]
    return points


def _almost_equal(left: float, right: float) -> bool:
    return abs(left - right) < 0.01


def _fmt(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")
