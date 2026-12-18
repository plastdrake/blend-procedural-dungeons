"""Route, station, cave-path, and guided-path generation for Cave Crafter."""

import math
import random
from typing import List, Optional, Tuple

if __package__:
    from .cave_domain import CavePath, Station, Vector3
else:
    from cave_domain import CavePath, Station, Vector3

SAMPLES_PER_SEGMENT = 12


def _opening_half_span(stations: List[Station], tunnel_width: float) -> int:
    average_spacing = (
        sum(
            math.dist(first[:3], second[:3])
            for first, second in zip(stations, stations[1:])
        )
        / max(1, len(stations) - 1)
    )
    return max(
        1,
        math.ceil((tunnel_width * 0.5) / max(average_spacing, 1e-6)),
    )


def _catmull_rom(p0: float, p1: float, p2: float, p3: float, t: float) -> float:
    return 0.5 * (
        2.0 * p1
        + (-p0 + p2) * t
        + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t * t
        + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t * t * t
    )


def _sample_route(
    points: List[Vector3],
    samples_per_segment: int,
    max_slope_degrees: float,
    closed: bool = False,
) -> List[Vector3]:
    stations = []
    max_grade = math.tan(math.radians(max_slope_degrees))

    segment_count = len(points) if closed else len(points) - 1
    for segment_index in range(segment_count):
        if closed:
            p0 = points[(segment_index - 1) % len(points)]
            p1 = points[segment_index]
            p2 = points[(segment_index + 1) % len(points)]
            p3 = points[(segment_index + 2) % len(points)]
        else:
            p0 = points[max(0, segment_index - 1)]
            p1 = points[segment_index]
            p2 = points[segment_index + 1]
            p3 = points[min(len(points) - 1, segment_index + 2)]

        for sample_index in range(samples_per_segment):
            t = sample_index / samples_per_segment
            x = _catmull_rom(p0[0], p1[0], p2[0], p3[0], t)
            y = _catmull_rom(p0[1], p1[1], p2[1], p3[1], t)
            z = _catmull_rom(p0[2], p1[2], p2[2], p3[2], t)
            if stations:
                previous_x, previous_y, previous_z = stations[-1]
                horizontal_distance = math.hypot(x - previous_x, y - previous_y)
                max_rise = max_grade * horizontal_distance
                z = max(previous_z - max_rise, min(previous_z + max_rise, z))
            stations.append((x, y, z))

    if closed:
        return stations

    end_x, end_y, end_z = points[-1]
    previous_x, previous_y, previous_z = stations[-1]
    horizontal_distance = math.hypot(end_x - previous_x, end_y - previous_y)
    max_rise = max_grade * horizontal_distance
    end_z = max(previous_z - max_rise, min(previous_z + max_rise, end_z))
    stations.append((end_x, end_y, end_z))
    return stations


def _interpolated_chamber_scales(
    position: float,
    chambers: List[Tuple[float, float, float, float]],
    period: Optional[float] = None,
) -> Tuple[float, float]:
    width_scale = 1.0
    height_scale = 1.0
    for center, chamber_width, chamber_height, radius in chambers:
        distance = abs(position - center)
        if period is not None:
            distance = min(distance, period - distance)
        if distance >= radius:
            continue
        weight = 0.5 * (1.0 + math.cos(math.pi * distance / radius))
        width_scale = max(width_scale, 1.0 + (chamber_width - 1.0) * weight)
        height_scale = max(height_scale, 1.0 + (chamber_height - 1.0) * weight)
    return width_scale, height_scale


def generate_stations(
    segments: int,
    segment_length: float,
    seed: int,
    turn_angle_degrees: float,
    chamber_count: int,
    chamber_scale: float,
    samples_per_segment: int = SAMPLES_PER_SEGMENT,
    chamber_length: float = 1.5,
    vertical_relief: float = 0.0,
    max_slope_degrees: float = 12.0,
    start: Vector3 = (0.0, 0.0, 0.0),
    initial_heading: float = 0.0,
    start_scale: float = 1.0,
    chamber_width_min: Optional[float] = None,
    chamber_width_max: Optional[float] = None,
    chamber_height_min: Optional[float] = None,
    chamber_height_max: Optional[float] = None,
    closed_loop: bool = False,
    first_segment_turn_degrees: Optional[float] = None,
    start_height_scale: float = 1.0,
) -> List[Station]:
    if segments < 1 or samples_per_segment < 1:
        raise ValueError("The route must contain at least one segment and sample.")
    if segment_length <= 0.0:
        raise ValueError("Segment length must be positive.")
    if not 0.0 <= max_slope_degrees < 90.0:
        raise ValueError("Maximum slope must be between 0 and 90 degrees.")

    rng = random.Random(seed)
    if closed_loop:
        radius = segment_length * segments / math.tau
        phase = rng.uniform(0.0, math.tau)
        points = []
        relief_amplitude = min(
            max(vertical_relief, 0.0) * 0.45,
            math.tan(math.radians(max_slope_degrees)) * radius * 0.2,
        )
        relief_phase = rng.uniform(0.0, math.tau)
        for index in range(segments):
            angle = phase + math.tau * index / segments
            radial_offset = rng.uniform(-0.08, 0.08) * segment_length
            point_radius = radius + radial_offset
            z = start[2] + relief_amplitude * math.sin(2.0 * angle + relief_phase)
            points.append(
                (
                    start[0] + math.cos(angle) * point_radius,
                    start[1] + math.sin(angle) * point_radius,
                    z,
                )
            )
    else:
        points = [start]
        heading = initial_heading
        max_rise = math.tan(math.radians(max_slope_degrees)) * segment_length
        for index in range(segments):
            turn_limit = math.radians(
                first_segment_turn_degrees
                if index == 0 and first_segment_turn_degrees is not None
                else turn_angle_degrees
            )
            heading += rng.uniform(-turn_limit, turn_limit)
            previous_x, previous_y, previous_z = points[-1]
            next_z = previous_z
            if vertical_relief > 0.0:
                next_z += rng.uniform(-max_rise, max_rise)
                next_z = max(
                    start[2] - vertical_relief,
                    min(start[2] + vertical_relief, next_z),
                )
            points.append(
                (
                    previous_x + math.cos(heading) * segment_length,
                    previous_y + math.sin(heading) * segment_length,
                    next_z,
                )
            )

    chamber_slots = list(range(segments)) if closed_loop else list(range(1, segments))
    selected_chambers = rng.sample(
        chamber_slots, min(max(chamber_count, 0), len(chamber_slots))
    )
    width_min = chamber_width_min if chamber_width_min is not None else chamber_scale
    width_max = chamber_width_max if chamber_width_max is not None else chamber_scale
    height_min = (
        chamber_height_min
        if chamber_height_min is not None
        else 1.0 + (chamber_scale - 1.0) * 0.75
    )
    height_max = (
        chamber_height_max
        if chamber_height_max is not None
        else height_min
    )
    chambers = [
        (
            float(center),
            rng.uniform(width_min, max(width_min, width_max)),
            rng.uniform(height_min, max(height_min, height_max)),
            chamber_length * rng.uniform(0.8, 1.25),
        )
        for center in selected_chambers
    ]
    centerline = _sample_route(
        points, samples_per_segment, max_slope_degrees, closed=closed_loop
    )

    stations = []
    for index, (x, y, z) in enumerate(centerline):
        route_position = index / samples_per_segment
        width_scale, height_scale = _interpolated_chamber_scales(
            route_position, chambers, period=segments if closed_loop else None
        )
        if not closed_loop and route_position < 1.0:
            blend = route_position * route_position * (3.0 - 2.0 * route_position)
            width_scale = start_scale + (width_scale - start_scale) * blend
            height_scale = (
                start_height_scale
                + (height_scale - start_height_scale) * blend
            )
        stations.append(
            Station(
                x,
                y,
                z,
                width_scale,
                height_scale,
            )
        )
    return stations


def _unit_tangent(
    stations: List[Station], index: int, closed: bool = False
) -> Vector3:
    if closed:
        previous = stations[(index - 1) % len(stations)]
        following = stations[(index + 1) % len(stations)]
    else:
        previous = stations[max(0, index - 1)]
        following = stations[min(len(stations) - 1, index + 1)]
    dx = following.x - previous.x
    dy = following.y - previous.y
    dz = following.z - previous.z
    length = math.sqrt(dx * dx + dy * dy + dz * dz)
    if length == 0.0:
        return (1.0, 0.0, 0.0)
    return (dx / length, dy / length, dz / length)


def _opening_side(
    main: List[Station],
    index: int,
    branch: List[Station],
    closed: bool = False,
) -> int:
    tangent_x, tangent_y, _ = _unit_tangent(main, index, closed=closed)
    lateral_x, lateral_y = -tangent_y, tangent_x
    branch_dx = branch[1].x - branch[0].x
    branch_dy = branch[1].y - branch[0].y
    return 1 if branch_dx * lateral_x + branch_dy * lateral_y >= 0.0 else -1


def _opening_side_toward(
    stations: List[Station],
    index: int,
    other_stations: List[Station],
    other_index: int,
    closed: bool = False,
    other_closed: bool = False,
) -> int:
    tangent_x, tangent_y, _ = _unit_tangent(stations, index, closed=closed)
    lateral_x, lateral_y = -tangent_y, tangent_x
    other_tangent = _unit_tangent(
        other_stations, other_index, closed=other_closed
    )
    direction = other_tangent[0] * lateral_x + other_tangent[1] * lateral_y
    if abs(direction) < 1e-6:
        offset_x = other_stations[other_index].x - stations[index].x
        offset_y = other_stations[other_index].y - stations[index].y
        direction = offset_x * lateral_x + offset_y * lateral_y
    return 1 if direction >= 0.0 else -1


def _horizontal_lateral(tangent: Vector3) -> Tuple[float, float]:
    horizontal_length = math.hypot(tangent[0], tangent[1])
    if horizontal_length == 0.0:
        return (0.0, 1.0)
    return (-tangent[1] / horizontal_length, tangent[0] / horizontal_length)


def _route_distances(stations: List[Station]) -> List[float]:
    distances = [0.0]
    for previous, current in zip(stations, stations[1:]):
        distances.append(
            distances[-1]
            + math.dist(previous[:3], current[:3])
        )
    return distances


def _has_self_clearance(
    stations: List[Station],
    tunnel_width: float,
    attachments: Optional[List[int]] = None,
    clearance_margin: float = 0.25,
) -> bool:
    distances = _route_distances(stations)
    attachment_distances = [
        (distances[index], tunnel_width * 1.5 * stations[index].scale)
        for index in attachments or []
    ]
    for first_index, first in enumerate(stations):
        for second_index in range(first_index + 1, len(stations)):
            second = stations[second_index]
            if any(
                abs(distances[index] - attachment_distance) <= exclusion_radius
                for index in (first_index, second_index)
                for attachment_distance, exclusion_radius in attachment_distances
            ):
                continue
            clearance = (
                tunnel_width * 0.5 * (first.scale + second.scale)
                + clearance_margin
            )
            if distances[second_index] - distances[first_index] < max(
                tunnel_width * 1.5, clearance
            ):
                continue
            if math.dist(first[:3], second[:3]) < clearance:
                return False
    return True


def _has_route_clearance(
    stations: List[Station],
    attachments: List[int],
    other_routes: List[Tuple[List[Station], List[int]]],
    tunnel_width: float,
    self_attachments: Optional[List[int]] = None,
    clearance_margin: float = 0.25,
) -> bool:
    candidate_distances = _route_distances(stations)
    for other_stations, other_attachments in other_routes:
        other_distances = _route_distances(other_stations)
        candidate_attachment_distances = [
            (
                candidate_distances[index],
                tunnel_width * 1.5 * stations[index].scale,
            )
            for index in attachments
        ]
        other_attachment_distances = [
            (
                other_distances[index],
                tunnel_width * 1.5 * other_stations[index].scale,
            )
            for index in other_attachments
        ]

        for candidate_index, candidate in enumerate(stations):
            if any(
                abs(candidate_distances[candidate_index] - attachment_distance)
                <= exclusion_radius
                for attachment_distance, exclusion_radius
                in candidate_attachment_distances
            ):
                continue
            for other_index, other in enumerate(other_stations):
                if any(
                    abs(other_distances[other_index] - attachment_distance)
                    <= exclusion_radius
                    for attachment_distance, exclusion_radius
                    in other_attachment_distances
                ):
                    continue
                clearance = tunnel_width * 0.5 * (
                    candidate.scale + other.scale
                ) + clearance_margin
                if math.dist(candidate[:3], other[:3]) < clearance:
                    return False
    return _has_self_clearance(
        stations,
        tunnel_width,
        self_attachments,
        clearance_margin,
    )


def _make_loop(
    start: Station,
    end: Station,
    start_tangent: Vector3,
    end_tangent: Vector3,
    segment_length: float,
    seed: int,
    max_slope_degrees: float,
) -> Optional[List[Station]]:
    dx = end.x - start.x
    dy = end.y - start.y
    chord_length = math.hypot(dx, dy)
    if chord_length == 0.0:
        return None

    normal_x, normal_y = -dy / chord_length, dx / chord_length
    rng = random.Random(seed)
    offset = rng.choice((-1.0, 1.0)) * max(
        segment_length * 1.5, chord_length * 0.45
    )
    control_length = min(segment_length, chord_length * 0.45)
    p0 = (start.x, start.y)
    p1 = (
        start.x + start_tangent[0] * control_length + normal_x * offset,
        start.y + start_tangent[1] * control_length + normal_y * offset,
    )
    p2 = (
        end.x - end_tangent[0] * control_length + normal_x * offset,
        end.y - end_tangent[1] * control_length + normal_y * offset,
    )
    p3 = (end.x, end.y)

    sample_count = max(
        4 * SAMPLES_PER_SEGMENT,
        int((chord_length + abs(offset) * 2.0) / segment_length)
        * SAMPLES_PER_SEGMENT,
    )
    points = []
    for index in range(sample_count + 1):
        t = index / sample_count
        one_minus_t = 1.0 - t
        x = (
            one_minus_t**3 * p0[0]
            + 3.0 * one_minus_t**2 * t * p1[0]
            + 3.0 * one_minus_t * t**2 * p2[0]
            + t**3 * p3[0]
        )
        y = (
            one_minus_t**3 * p0[1]
            + 3.0 * one_minus_t**2 * t * p1[1]
            + 3.0 * one_minus_t * t**2 * p2[1]
            + t**3 * p3[1]
        )
        points.append((x, y))

    distances = [0.0]
    for index in range(1, len(points)):
        distances.append(
            distances[-1]
            + math.hypot(
                points[index][0] - points[index - 1][0],
                points[index][1] - points[index - 1][1],
            )
        )
    total_distance = distances[-1]
    if total_distance == 0.0:
        return None
    grade = abs(end.z - start.z) / total_distance
    if grade > math.tan(math.radians(max_slope_degrees)):
        return None

    height_delta = end.z - start.z
    return [
        Station(
            x,
            y,
            start.z + height_delta * distances[index] / total_distance,
            start.scale
            + (end.scale - start.scale)
            * (distances[index] / total_distance)
            * (distances[index] / total_distance)
            * (3.0 - 2.0 * distances[index] / total_distance),
            start.height_scale
            + (end.height_scale - start.height_scale)
            * (distances[index] / total_distance)
            * (distances[index] / total_distance)
            * (3.0 - 2.0 * distances[index] / total_distance),
        )
        for index, (x, y) in enumerate(points)
    ]


def generate_cave_paths(
    segments: int,
    segment_length: float,
    seed: int,
    turn_angle_degrees: float,
    chamber_count: int,
    chamber_scale: float,
    chamber_length: float,
    vertical_relief: float,
    max_slope_degrees: float,
    side_passage_count: int,
    branch_length: int,
    loop_count: int,
    tunnel_width: float,
    chamber_width_min: Optional[float] = None,
    chamber_width_max: Optional[float] = None,
    chamber_height_min: Optional[float] = None,
    chamber_height_max: Optional[float] = None,
    closed_main_loop: bool = False,
) -> List[CavePath]:
    main = generate_stations(
        segments=segments,
        segment_length=segment_length,
        seed=seed,
        turn_angle_degrees=turn_angle_degrees,
        chamber_count=chamber_count,
        chamber_scale=chamber_scale,
        chamber_length=chamber_length,
        vertical_relief=vertical_relief,
        max_slope_degrees=max_slope_degrees,
        chamber_width_min=chamber_width_min,
        chamber_width_max=chamber_width_max,
        chamber_height_min=chamber_height_min,
        chamber_height_max=chamber_height_max,
        closed_loop=closed_main_loop,
    )
    main_openings = []
    paths = [
        CavePath(main, main_openings, "main", closed_main_loop)
    ]
    endpoint_margin = 2
    if not closed_main_loop:
        endpoint_margin = max(
            endpoint_margin,
            math.ceil(
                (_opening_half_span(main, tunnel_width) + 1)
                / SAMPLES_PER_SEGMENT
            ),
        )
    rng = random.Random(seed ^ 0xB4A6C)
    main_attachments = []
    accepted_routes = [(main, main_attachments)]

    loop_candidates = []
    for first in range(endpoint_margin, segments - endpoint_margin):
        for second in range(
            first + 3, segments - endpoint_margin
        ):
            first_index = first * SAMPLES_PER_SEGMENT
            second_index = second * SAMPLES_PER_SEGMENT
            start, end = main[first_index], main[second_index]
            distance = math.hypot(end.x - start.x, end.y - start.y)
            if distance < tunnel_width * 1.3:
                continue
            if distance + segment_length * 2.0 < tunnel_width * 1.5:
                continue
            loop_candidates.append((first_index, second_index, distance))
    rng.shuffle(loop_candidates)

    used_anchors = set()
    loops_created = 0
    minimum_anchor_gap = max(
        3, math.ceil(tunnel_width * 2.2 / segment_length)
    )

    def anchors_are_separated(first_index: int, second_index: int) -> bool:
        first_segment = first_index // SAMPLES_PER_SEGMENT
        second_segment = second_index // SAMPLES_PER_SEGMENT
        distance = abs(first_segment - second_segment)
        if closed_main_loop:
            distance = min(distance, segments - distance)
        return distance >= minimum_anchor_gap

    for loop_index, (first_index, second_index, _) in enumerate(loop_candidates):
        if loops_created >= max(loop_count, 0):
            break
        if first_index in used_anchors or second_index in used_anchors:
            continue
        if not anchors_are_separated(first_index, second_index):
            continue
        if any(
            not anchors_are_separated(anchor, first_index)
            or not anchors_are_separated(anchor, second_index)
            for anchor in used_anchors
        ):
            continue
        start_tangent = _unit_tangent(main, first_index, closed=closed_main_loop)
        end_tangent = _unit_tangent(main, second_index, closed=closed_main_loop)
        side = rng.choice((-1.0, 1.0))
        start_lateral = _horizontal_lateral(start_tangent)
        end_lateral = _horizontal_lateral(end_tangent)
        start_lateral = (start_lateral[0] * side, start_lateral[1] * side)
        end_lateral = (end_lateral[0] * side, end_lateral[1] * side)
        start_anchor = main[first_index]
        end_anchor = main[second_index]
        start_portal = Station(
            start_anchor.x
            + start_lateral[0] * tunnel_width * start_anchor.scale * 0.5,
            start_anchor.y
            + start_lateral[1] * tunnel_width * start_anchor.scale * 0.5,
            start_anchor.z,
            start_anchor.scale,
            start_anchor.height_scale,
        )
        end_portal = Station(
            end_anchor.x
            + end_lateral[0] * tunnel_width * end_anchor.scale * 0.5,
            end_anchor.y
            + end_lateral[1] * tunnel_width * end_anchor.scale * 0.5,
            end_anchor.z,
            end_anchor.scale,
            end_anchor.height_scale,
        )
        loop = None
        for attempt in range(8):
            candidate = _make_loop(
                start_portal,
                end_portal,
                (start_lateral[0], start_lateral[1], 0.0),
                (end_lateral[0], end_lateral[1], 0.0),
                segment_length,
                seed + 7919 * (loop_index + 1) + attempt * 104729,
                max_slope_degrees,
            )
            if candidate is not None and             _has_route_clearance(
                candidate,
                [0, len(candidate) - 1],
                [
                    (main, main_attachments + [first_index, second_index])
                ] + accepted_routes[1:],
                tunnel_width,
            ):
                loop = candidate
                break
        if loop is None or not _has_route_clearance(
            loop, [0, len(loop) - 1], [], tunnel_width
        ):
            continue

        main_openings.append(
            (
                first_index,
                side,
            )
        )
        main_openings.append(
            (second_index, side)
        )
        paths.append(
            CavePath(
                loop,
                [],
                "loop",
                False,
                ((first_index, 0), (second_index, len(loop) - 1)),
            )
        )
        accepted_routes.append((loop, [0, len(loop) - 1]))
        used_anchors.update((first_index, second_index))
        loops_created += 1

    loop_paths = paths[1:]
    branch_paths = []
    branch_slots = list(range(endpoint_margin, segments - endpoint_margin))
    rng.shuffle(branch_slots)
    selected_branches = []
    for candidate_segment in branch_slots:
        candidate_index = candidate_segment * SAMPLES_PER_SEGMENT
        if any(
            not anchors_are_separated(candidate_index, anchor)
            for anchor in used_anchors
        ):
            continue
        if any(
            not anchors_are_separated(
                candidate_index, selected * SAMPLES_PER_SEGMENT
            )
            for selected in selected_branches
        ):
            continue
        selected_branches.append(candidate_segment)
        if len(selected_branches) >= max(side_passage_count, 0):
            break
    for branch_index, anchor_segment in enumerate(selected_branches):
        anchor_index = anchor_segment * SAMPLES_PER_SEGMENT
        anchor = main[anchor_index]
        tangent = _unit_tangent(main, anchor_index, closed=closed_main_loop)
        main_heading = math.atan2(tangent[1], tangent[0])
        branch = None
        for attempt in range(8):
            side = rng.choice((-1.0, 1.0))
            branch_heading = main_heading + side * math.pi * 0.5
            lateral_x, lateral_y = _horizontal_lateral(tangent)
            branch_start = (
                anchor.x + lateral_x * side * tunnel_width * anchor.scale * 0.5,
                anchor.y + lateral_y * side * tunnel_width * anchor.scale * 0.5,
                anchor.z,
            )
            candidate = generate_stations(
                segments=branch_length,
                segment_length=segment_length,
                seed=seed + 1009 * (branch_index + 1) + attempt * 1543,
                turn_angle_degrees=turn_angle_degrees,
                chamber_count=0,
                chamber_scale=chamber_scale,
                chamber_length=chamber_length,
                vertical_relief=vertical_relief,
                max_slope_degrees=max_slope_degrees,
                start=branch_start,
                initial_heading=branch_heading,
                start_scale=anchor.scale,
                first_segment_turn_degrees=0.0,
                start_height_scale=anchor.height_scale,
            )
            candidate_routes = [
                (main, main_attachments + [anchor_index])
            ] + accepted_routes[1:]
            if _has_route_clearance(
                candidate, [0], candidate_routes, tunnel_width
            ):
                branch = candidate
                break
        if branch is None:
            continue

        main_openings.append(
            (
                anchor_index,
                _opening_side(main, anchor_index, branch, closed=closed_main_loop),
            )
        )
        main_attachments.append(anchor_index)
        branch_paths.append(
            CavePath(branch, [], "branch", False, ((anchor_index, 0),))
        )
        accepted_routes.append((branch, [0]))

    return [paths[0]] + branch_paths + loop_paths


def build_guided_cave_paths(
    main_points: List[Vector3],
    secondary_guides: List[Tuple[str, List[Vector3]]],
    chamber_guides: List[Tuple[Vector3, float, float, float]],
    tunnel_width: float,
    max_slope_degrees: float,
    closed_main_loop: bool = False,
) -> List[CavePath]:
    if len(main_points) < 2:
        raise ValueError("The main guide needs at least two control points.")
    if tunnel_width <= 0.0:
        raise ValueError("Tunnel width must be positive.")

    def apply_chambers(points: List[Vector3]) -> List[Station]:
        stations = []
        for point in points:
            width_scale = 1.0
            height_scale = 1.0
            for center, radius, chamber_width, chamber_height in chamber_guides:
                if radius <= 0.0:
                    continue
                distance = math.dist(point, center)
                if distance >= radius:
                    continue
                weight = 0.5 * (1.0 + math.cos(math.pi * distance / radius))
                width_scale = min(
                    16.0,
                    width_scale + (chamber_width - 1.0) * weight,
                )
                height_scale = min(
                    10.0,
                    height_scale + (chamber_height - 1.0) * weight,
                )
            stations.append(
                Station(*point, width_scale, height_scale)
            )
        return stations

    sampled_main = _sample_route(
        main_points,
        SAMPLES_PER_SEGMENT,
        max_slope_degrees,
        closed=closed_main_loop,
    )
    main = apply_chambers(sampled_main)
    main_openings = []
    paths = [CavePath(main, main_openings, "main", closed_main_loop)]
    main_distances = _route_distances(main)
    if closed_main_loop:
        main_distances.append(
            main_distances[-1] + math.dist(main[-1][:3], main[0][:3])
        )

    def route_distance_delta(
        distances: List[float],
        first_index: int,
        second_index: int,
        closed: bool,
    ) -> float:
        distance = abs(distances[first_index] - distances[second_index])
        if closed:
            distance = min(distance, distances[-1] - distance)
        return distance

    def near_existing_junction(
        distances: List[float],
        stations: List[Station],
        index: int,
        attachments: List[int],
        closed: bool,
    ) -> bool:
        for attachment in attachments:
            distance = abs(distances[index] - distances[attachment])
            if closed:
                total_distance = distances[-1]
                distance = min(distance, total_distance - distance)
            if (
                distance
                <= tunnel_width * 1.5 * stations[attachment].scale
            ):
                return True
        return False

    def inside_shared_volume(
        first: Station, second: Station
    ) -> bool:
        return any(
            radius > 0.0
            and math.dist(first[:3], center) <= radius
            and math.dist(second[:3], center) <= radius
            for center, radius, _, _ in chamber_guides
        )

    def crosses_transversely(
        first_route: List[Station],
        first_index: int,
        second_route: List[Station],
        second_index: int,
        first_closed: bool = False,
        second_closed: bool = False,
    ) -> bool:
        first_tangent = _unit_tangent(
            first_route, first_index, closed=first_closed
        )
        second_tangent = _unit_tangent(
            second_route, second_index, closed=second_closed
        )
        tangent_dot = sum(
            first_tangent[axis] * second_tangent[axis]
            for axis in range(3)
        )
        return abs(tangent_dot) < 0.98

    def find_self_junctions(
        stations: List[Station],
        closed: bool,
        existing_attachments: List[int],
    ) -> List[Tuple[int, int, int, int]]:
        distances = _route_distances(stations)
        if closed:
            distances.append(
                distances[-1]
                + math.dist(stations[-1][:3], stations[0][:3])
            )
        total_distance = distances[-1]
        minimum_gap = tunnel_width * 2.2
        endpoint_margin = tunnel_width * 1.5
        candidates = []
        for first_index, first in enumerate(stations):
            if (
                not closed
                and (
                    distances[first_index] <= endpoint_margin
                    or total_distance - distances[first_index] <= endpoint_margin
                )
            ):
                continue
            if near_existing_junction(
                distances,
                stations,
                first_index,
                existing_attachments,
                closed,
            ):
                continue
            for second_index in range(first_index + 1, len(stations)):
                separation = route_distance_delta(
                    distances, first_index, second_index, closed
                )
                if separation < minimum_gap:
                    continue
                if (
                    not closed
                    and (
                        distances[second_index] <= endpoint_margin
                        or total_distance - distances[second_index]
                        <= endpoint_margin
                    )
                ):
                    continue
                if near_existing_junction(
                    distances,
                    stations,
                    second_index,
                    existing_attachments,
                    closed,
                ):
                    continue
                second = stations[second_index]
                spatial_distance = math.dist(first[:3], second[:3])
                clearance = tunnel_width * 0.5 * (
                    first.scale + second.scale
                )
                volume_join = (
                    inside_shared_volume(first, second)
                    and spatial_distance <= clearance
                )
                direct_crossing = (
                    spatial_distance <= clearance
                    and crosses_transversely(
                        stations,
                        first_index,
                        stations,
                        second_index,
                        first_closed=closed,
                        second_closed=closed,
                    )
                )
                if volume_join or direct_crossing:
                    candidates.append(
                        (spatial_distance, first_index, second_index)
                    )

        selected = []
        for _, first_index, second_index in sorted(candidates):
            if any(
                route_distance_delta(
                    distances, first_index, previous_first, closed
                )
                < minimum_gap
                and route_distance_delta(
                    distances, second_index, previous_second, closed
                )
                < minimum_gap
                for previous_first, previous_second, _, _ in selected
            ):
                continue
            first_side = _opening_side_toward(
                stations,
                first_index,
                stations,
                second_index,
                closed=closed,
                other_closed=closed,
            )
            second_side = _opening_side_toward(
                stations,
                second_index,
                stations,
                first_index,
                closed=closed,
                other_closed=closed,
            )
            selected.append(
                (first_index, second_index, first_side, second_side)
            )
        return selected

    attached_indices = []
    main_self_junctions = find_self_junctions(
        main, closed_main_loop, attached_indices
    )
    main_connections = []
    for first_index, second_index, first_side, second_side in (
        main_self_junctions
    ):
        main_openings.extend(
            ((first_index, first_side), (second_index, second_side))
        )
        main_connections.append((0, first_index, second_index))
        attached_indices.extend((first_index, second_index))
    if not _has_self_clearance(
        main,
        tunnel_width,
        attached_indices,
        clearance_margin=0.0,
    ):
        raise ValueError(
            "The Main Path overlaps itself outside its chamber volumes."
        )
    paths = [
        CavePath(
            main,
            main_openings,
            "main",
            closed_main_loop,
            connections=tuple(main_connections),
        )
    ]
    accepted_routes = [(main, attached_indices)]

    for guide_index, (kind, guide_points) in enumerate(secondary_guides, start=1):
        if kind not in {"branch", "loop"}:
            raise ValueError(
                f"Guide {guide_index} has unsupported type '{kind}'."
            )
        if len(guide_points) < 2:
            raise ValueError(
                f"Guide {guide_index} needs at least two control points."
            )
        sampled_guide = _sample_route(
            guide_points, SAMPLES_PER_SEGMENT, max_slope_degrees
        )
        route = apply_chambers(sampled_guide)
        endpoint_samples = (
            (0, len(route) - 1) if kind == "loop" else (0,)
        )
        anchor_indices = []
        portal_sides = []
        for endpoint_index in endpoint_samples:
            endpoint = route[endpoint_index]
            anchor_index = min(
                range(len(main)),
                key=lambda index: math.dist(endpoint[:3], main[index][:3]),
            )
            anchor = main[anchor_index]
            if math.dist(endpoint[:3], anchor[:3]) > tunnel_width * 2.0:
                raise ValueError(
                    f"Guide {guide_index} {kind} endpoint is too far from "
                    "the main passage; move it within twice the tunnel width."
                )
            direction = route if endpoint_index == 0 else list(reversed(route))
            side = _opening_side(
                main, anchor_index, direction, closed=closed_main_loop
            )
            tangent = _unit_tangent(
                main, anchor_index, closed=closed_main_loop
            )
            lateral = _horizontal_lateral(tangent)
            route[endpoint_index] = Station(
                anchor.x + side * lateral[0] * tunnel_width * anchor.scale * 0.5,
                anchor.y + side * lateral[1] * tunnel_width * anchor.scale * 0.5,
                anchor.z,
                route[endpoint_index].scale,
                route[endpoint_index].height_scale,
            )
            anchor_indices.append(anchor_index)
            portal_sides.append(side)

        if kind == "loop":
            first_distance = main_distances[anchor_indices[0]]
            second_distance = main_distances[anchor_indices[1]]
            anchor_gap = abs(first_distance - second_distance)
            if closed_main_loop:
                anchor_gap = min(
                    anchor_gap, main_distances[-1] - anchor_gap
                )
            if anchor_gap < tunnel_width * 2.2:
                raise ValueError(
                    f"Guide {guide_index} loop endpoints are too close "
                    "together on the main passage."
                )

        for anchor_index, side in zip(anchor_indices, portal_sides):
            if any(
                abs(main_distances[anchor_index] - main_distances[used_index])
                < tunnel_width * 2.2
                for used_index in attached_indices
            ):
                raise ValueError(
                    f"Guide {guide_index} connects too close to another "
                    "passage opening."
                )
        route_attachment_indices = [
            0 if index == 0 else len(route) - 1
            for index in range(len(anchor_indices))
        ]
        route_distances = _route_distances(route)
        self_junctions = find_self_junctions(
            route, False, route_attachment_indices
        )
        self_attachment_indices = [
            station_index
            for first_index, second_index, _, _ in self_junctions
            for station_index in (first_index, second_index)
        ]
        pending_connections = []
        min_connection_gap = tunnel_width * 2.2

        for target_path_index, target_path in enumerate(paths):
            target_route = target_path.stations
            target_attachments = list(
                accepted_routes[target_path_index][1]
            )
            if target_path_index == 0:
                target_attachments.extend(anchor_indices)
            target_distances = _route_distances(target_route)
            target_closed = target_path.closed
            if target_closed:
                target_distances.append(
                    target_distances[-1]
                    + math.dist(target_route[-1][:3], target_route[0][:3])
                )
            candidates = []
            for own_index, own_station in enumerate(route):
                if near_existing_junction(
                    route_distances,
                    route,
                    own_index,
                    route_attachment_indices + self_attachment_indices,
                    False,
                ):
                    continue
                for target_index, target_station in enumerate(target_route):
                    if near_existing_junction(
                        target_distances,
                        target_route,
                        target_index,
                        target_attachments,
                        target_closed,
                    ):
                        continue
                    distance = math.dist(
                        own_station[:3], target_station[:3]
                    )
                    clearance = tunnel_width * 0.5 * (
                        own_station.scale + target_station.scale
                    )
                    volume_join = (
                        inside_shared_volume(own_station, target_station)
                        and distance <= clearance
                    )
                    direct_crossing = (
                        distance <= clearance
                        and crosses_transversely(
                            route,
                            own_index,
                            target_route,
                            target_index,
                            second_closed=target_closed,
                        )
                    )
                    if volume_join or direct_crossing:
                        candidates.append(
                            (distance, own_index, target_index)
                        )

            selected = []
            for _, own_index, target_index in sorted(candidates):
                if any(
                    route_distance_delta(
                        route_distances,
                        own_index,
                        previous_own_index,
                        False,
                    )
                    < min_connection_gap
                    and route_distance_delta(
                        target_distances,
                        target_index,
                        previous_target_index,
                        target_closed,
                    )
                    < min_connection_gap
                    for previous_own_index, previous_target_index in selected
                ):
                    continue
                selected.append((own_index, target_index))

            for own_index, target_index in selected:
                target_side = _opening_side_toward(
                    target_route,
                    target_index,
                    route,
                    own_index,
                    closed=target_closed,
                )
                own_side = _opening_side_toward(
                    route,
                    own_index,
                    target_route,
                    target_index,
                    other_closed=target_closed,
                )
                pending_connections.append(
                    (
                        target_path_index,
                        target_index,
                        own_index,
                        target_side,
                        own_side,
                    )
                )

        own_junction_indices = (
            route_attachment_indices
            + self_attachment_indices
            + [
                own_index
                for _, _, own_index, _, _ in pending_connections
            ]
        )
        target_junction_indices = {0: list(anchor_indices)}
        for target_index, station_index, _, _, _ in pending_connections:
            target_junction_indices.setdefault(target_index, []).append(
                station_index
            )
        collision_routes = [
            (
                target_route,
                target_attachments
                + target_junction_indices.get(target_path_index, []),
            )
            for target_path_index, (target_route, target_attachments)
            in enumerate(accepted_routes)
        ]
        if not _has_route_clearance(
            route,
            own_junction_indices,
            collision_routes,
            tunnel_width,
            self_attachments=own_junction_indices,
            clearance_margin=0.0,
        ):
            raise ValueError(
                f"Guide {guide_index} overlaps another cave section outside "
                "its junctions or chamber volumes."
            )

        for anchor_index, side in zip(anchor_indices, portal_sides):
            main_openings.append((anchor_index, side))
        main_attachments = accepted_routes[0][1]
        main_attachments.extend(anchor_indices)
        route_openings = []
        route_connections = [
            (len(paths), first_index, second_index)
            for first_index, second_index, _, _ in self_junctions
        ]
        for first_index, second_index, first_side, second_side in (
            self_junctions
        ):
            route_openings.extend(
                (
                    (first_index, first_side),
                    (second_index, second_side),
                )
            )
        for (
            target_path_index,
            target_index,
            own_index,
            target_side,
            own_side,
        ) in pending_connections:
            paths[target_path_index].openings.append(
                (target_index, target_side)
            )
            route_openings.append((own_index, own_side))
            route_connections.append(
                (target_path_index, target_index, own_index)
            )
            accepted_routes[target_path_index][1].append(target_index)
        attachments = tuple(
            zip(anchor_indices, route_attachment_indices)
        )
        paths.append(
            CavePath(
                route,
                route_openings,
                kind,
                False,
                attachments,
                tuple(route_connections),
            )
        )
        accepted_routes.append((route, own_junction_indices))

    return paths
