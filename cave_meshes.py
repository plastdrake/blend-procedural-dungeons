"""Pure-Python tunnel and cave-system mesh generation for Cave Crafter."""

import math
import random
from typing import List, Optional, Tuple


if __package__:
    from .cave_domain import CavePath, Face, Station, Vector3
    from .cave_noise import (
        MAX_ROCK_SHARPNESS,
        MIN_ROCK_SHARPNESS,
        ROCK_DISPLACEMENT_FRACTION,
        ROCK_FEATURE_SIZE,
        RockNoiseField,
    )
    from .cave_paths import (
        SAMPLES_PER_SEGMENT,
        _opening_half_span,
        _unit_tangent,
    )
else:
    from cave_domain import CavePath, Face, Station, Vector3
    from cave_noise import (
        MAX_ROCK_SHARPNESS,
        MIN_ROCK_SHARPNESS,
        ROCK_DISPLACEMENT_FRACTION,
        ROCK_FEATURE_SIZE,
        RockNoiseField,
    )
    from cave_paths import (
        SAMPLES_PER_SEGMENT,
        _opening_half_span,
        _unit_tangent,
    )


ARCH_SEGMENTS = 24
WALL_SEGMENTS = 8
FLOOR_SEGMENTS = 8
PORTAL_HEIGHT_SCALE = 0.72


def _curvature_safe_section_scales(stations, profile, closed):
    section_scales = [
        (station.scale, station.height_scale)
        for station in stations
    ]
    if len(stations) < 3:
        return section_scales

    start = 0 if closed else 1
    stop = len(stations) if closed else len(stations) - 1
    for index in range(start, stop):
        previous = stations[(index - 1) % len(stations)]
        station = stations[index]
        following = stations[(index + 1) % len(stations)]
        incoming = tuple(
            station[axis] - previous[axis]
            for axis in range(3)
        )
        outgoing = tuple(
            following[axis] - station[axis]
            for axis in range(3)
        )
        incoming_length = math.sqrt(sum(value * value for value in incoming))
        outgoing_length = math.sqrt(sum(value * value for value in outgoing))
        if incoming_length <= 1e-8 or outgoing_length <= 1e-8:
            continue
        incoming = tuple(value / incoming_length for value in incoming)
        outgoing = tuple(value / outgoing_length for value in outgoing)
        turn = tuple(
            outgoing[axis] - incoming[axis]
            for axis in range(3)
        )
        turn_length = math.sqrt(sum(value * value for value in turn))
        if turn_length <= 1e-8:
            continue
        turn_normal = tuple(value / turn_length for value in turn)
        turn_angle = math.acos(
            max(
                -1.0,
                min(
                    1.0,
                    sum(incoming[axis] * outgoing[axis] for axis in range(3)),
                ),
            )
        )
        average_spacing = (incoming_length + outgoing_length) * 0.5
        curvature_radius = average_spacing / turn_angle

        tangent = _unit_tangent(stations, index, closed=closed)
        horizontal_length = math.hypot(tangent[0], tangent[1])
        if horizontal_length <= 1e-8:
            continue
        lateral = (
            -tangent[1] / horizontal_length,
            tangent[0] / horizontal_length,
            0.0,
        )
        up = (
            -tangent[2] * tangent[0] / horizontal_length,
            -tangent[2] * tangent[1] / horizontal_length,
            horizontal_length,
        )
        maximum_inward_offset = max(
            sum(
                turn_normal[axis]
                * (
                    lateral[axis] * local_x * station.scale
                    + up[axis] * local_z * station.height_scale
                )
                for axis in range(3)
            )
            for local_x, local_z in profile
        )
        safe_radius = curvature_radius * 0.8
        if maximum_inward_offset <= safe_radius:
            continue
        scale = safe_radius / maximum_inward_offset
        section_scales[index] = (
            station.scale * scale,
            station.height_scale * scale,
        )
    return section_scales


def build_cave_mesh(
    stations: List[Station],
    tunnel_width: float,
    tunnel_height: float,
    roughness: float,
    seed: int,
    arch_segments: int = ARCH_SEGMENTS,
    openings: Optional[List[Tuple[int, int]]] = None,
    closed: bool = False,
    portal_stations: Optional[List[int]] = None,
    floor_roughness: float = 0.35,
    rock_scale: float = 1.0,
    corridor_distortion: float = 0.0,
    corridor_distortion_scale: float = 6.0,
    rock_sharpness: float = 1.0,
) -> Tuple[List[Vector3], List[Face]]:
    if tunnel_width <= 0.0 or tunnel_height <= 0.0:
        raise ValueError("Tunnel width and height must be positive.")
    if arch_segments < 4:
        raise ValueError("The cave arch needs at least four segments.")
    if rock_scale <= 0.0:
        raise ValueError("Rock scale must be positive.")
    if corridor_distortion < 0.0:
        raise ValueError("Corridor distortion cannot be negative.")
    if corridor_distortion_scale <= 0.0:
        raise ValueError("Corridor distortion scale must be positive.")
    if not MIN_ROCK_SHARPNESS <= rock_sharpness <= MAX_ROCK_SHARPNESS:
        raise ValueError(
            f"Rock sharpness must be between {MIN_ROCK_SHARPNESS} and "
            f"{MAX_ROCK_SHARPNESS}."
        )
    corridor_distortion = min(corridor_distortion, 100.0)
    distortion_growth = max(1.0, corridor_distortion / 5.0)
    distortion_strength = (
        min(corridor_distortion, 1.0) * distortion_growth
    )
    maximum_bulge_fraction = distortion_strength * 0.3

    half_width = tunnel_width * 0.5
    shoulder_height = tunnel_height * PORTAL_HEIGHT_SCALE
    profile = [(-half_width, 0.0)]
    for index in range(1, WALL_SEGMENTS + 1):
        profile.append(
            (-half_width, shoulder_height * index / WALL_SEGMENTS)
        )
    left_wall_opening_indices = tuple(range(WALL_SEGMENTS + 1))
    for index in range(1, arch_segments):
        angle = math.pi * (1.0 - index / arch_segments)
        profile.append(
            (
                half_width * math.cos(angle),
                shoulder_height
                + (tunnel_height - shoulder_height) * math.sin(angle),
            )
        )
    right_shoulder_index = len(profile)
    profile.append((half_width, shoulder_height))
    right_floor_index = len(profile) - 1
    right_floor_index += WALL_SEGMENTS
    right_wall_opening_indices = tuple(
        range(right_shoulder_index - 1, right_floor_index)
    )
    for index in range(WALL_SEGMENTS - 1, -1, -1):
        profile.append(
            (half_width, shoulder_height * index / WALL_SEGMENTS)
        )
    right_floor_index = len(profile) - 1
    floor_profile_indices = {0}
    floor_profile_indices.update(
        range(right_floor_index, right_floor_index + FLOOR_SEGMENTS)
    )
    wall_profile_indices = set(range(1, WALL_SEGMENTS + 1))
    wall_profile_indices.update(
        range(right_shoulder_index, right_floor_index)
    )
    for index in range(1, FLOOR_SEGMENTS):
        blend = index / FLOOR_SEGMENTS
        profile.append((half_width - tunnel_width * blend, 0.0))
    portal_profile = [(-half_width, 0.0)]
    for index in range(1, WALL_SEGMENTS + 1):
        portal_profile.append(
            (-half_width, shoulder_height * index / WALL_SEGMENTS)
        )
    for index in range(1, arch_segments):
        blend = index / arch_segments
        portal_profile.append(
            (-half_width + tunnel_width * blend, shoulder_height)
        )
    portal_profile.append((half_width, shoulder_height))
    for index in range(WALL_SEGMENTS - 1, -1, -1):
        portal_profile.append(
            (half_width, shoulder_height * index / WALL_SEGMENTS)
        )
    for index in range(1, FLOOR_SEGMENTS):
        blend = index / FLOOR_SEGMENTS
        portal_profile.append((half_width - tunnel_width * blend, 0.0))

    def make_noise_field(
        control_spacing: int, profile_spacing: float, salt: int
    ):
        control_count = max(2, math.ceil(len(stations) / control_spacing))
        control_count += 0 if closed else 1
        profile_control_count = (
            math.ceil((len(profile) - 1) / profile_spacing) + 1
        )
        rng = random.Random(seed ^ salt)
        grid = [
            [rng.uniform(-1.0, 1.0) for _ in range(profile_control_count)]
            for _ in range(control_count)
        ]

        def sample(station_index: int, profile_index: int) -> float:
            station_coordinate = station_index / control_spacing
            station_floor = math.floor(station_coordinate)
            station_t = station_coordinate - station_floor
            station_t = station_t * station_t * (3.0 - 2.0 * station_t)
            profile_coordinate = profile_index / profile_spacing
            profile_floor = math.floor(profile_coordinate)
            profile_t = profile_coordinate - profile_floor
            profile_t = profile_t * profile_t * (3.0 - 2.0 * profile_t)
            first_row = station_floor % control_count if closed else min(
                station_floor, control_count - 1
            )
            second_row = (
                (station_floor + 1) % control_count
                if closed
                else min(station_floor + 1, control_count - 1)
            )
            first_column = min(profile_floor, profile_control_count - 1)
            second_column = min(profile_floor + 1, profile_control_count - 1)
            lower = (
                grid[first_row][first_column] * (1.0 - profile_t)
                + grid[first_row][second_column] * profile_t
            )
            upper = (
                grid[second_row][first_column] * (1.0 - profile_t)
                + grid[second_row][second_column] * profile_t
            )
            return lower * (1.0 - station_t) + upper * station_t

        return sample

    broad_noise = make_noise_field(
        max(1, round(SAMPLES_PER_SEGMENT * rock_scale)),
        3.0 * rock_scale,
        0x5EEDC0DE,
    )
    medium_noise = make_noise_field(
        max(1, round(SAMPLES_PER_SEGMENT // 3 * rock_scale)),
        1.5 * rock_scale,
        0x1A2B3C4D,
    )
    fine_noise = make_noise_field(
        max(1, round(SAMPLES_PER_SEGMENT // 6 * rock_scale)),
        1.0 * rock_scale,
        0xC0FFEE,
    )
    station_distances = [0.0]
    for first, second in zip(stations, stations[1:]):
        station_distances.append(
            station_distances[-1] + math.dist(first[:3], second[:3])
        )
    route_length = station_distances[-1]
    if closed:
        route_length += math.dist(stations[-1][:3], stations[0][:3])
    profile_distances = [0.0]
    for index, first in enumerate(profile):
        second = profile[(index + 1) % len(profile)]
        profile_distances.append(
            profile_distances[-1]
            + math.dist(first, second)
        )
    profile_perimeter = profile_distances[-1]
    section_scales = _curvature_safe_section_scales(
        stations,
        profile,
        closed,
    )
    rock_field = RockNoiseField(rock_scale, seed, rock_sharpness)
    if corridor_distortion > 0.0:
        maximum_profile_spacing = max(
            math.dist(profile[index], profile[(index + 1) % len(profile)])
            for index in range(len(profile))
        )
        maximum_station_spacing = max(
            (
                math.dist(first[:3], second[:3])
                for first, second in zip(stations, stations[1:])
            ),
            default=0.0,
        )
        if closed:
            maximum_station_spacing = max(
                maximum_station_spacing,
                math.dist(stations[-1][:3], stations[0][:3]),
            )
        maximum_station_scale = max(
            max(section_scale)
            for section_scale in section_scales
        )
        minimum_distortion_scale = maximum_station_spacing * 4.0
        effective_distortion_scale = max(
            corridor_distortion_scale,
            minimum_distortion_scale,
        )
        effective_profile_distortion_scale = max(
            maximum_profile_spacing * maximum_station_scale * 2.0,
            min(
                effective_distortion_scale * 0.3,
                min(half_width, tunnel_height) * maximum_station_scale * 1.5,
            ),
        )
    else:
        effective_distortion_scale = corridor_distortion_scale
        effective_profile_distortion_scale = corridor_distortion_scale
    distortion_coverage_threshold = (
        0.5 - min(1.0, corridor_distortion / 5.0)
    )

    def make_distance_noise_field(station_spacing: float, profile_spacing: float):
        station_cells = max(1, round(route_length / station_spacing))
        station_step = (
            route_length / station_cells
            if route_length > 1e-8
            else station_spacing
        )
        profile_cells = max(1, round(profile_perimeter / profile_spacing))
        profile_step = profile_perimeter / profile_cells
        station_count = station_cells if closed else station_cells + 1
        rng = random.Random(seed ^ 0xB5297A4D)
        grid = [
            [rng.uniform(-1.0, 1.0) for _ in range(profile_cells)]
            for _ in range(station_count)
        ]

        def sample(station_position: float, profile_position: float) -> float:
            station_coordinate = station_position / station_step
            if closed:
                station_coordinate %= station_cells
                first_row = math.floor(station_coordinate)
                second_row = (first_row + 1) % station_cells
                station_blend = station_coordinate - first_row
            else:
                station_coordinate = max(
                    0.0, min(float(station_cells), station_coordinate)
                )
                first_row = min(math.floor(station_coordinate), station_cells - 1)
                second_row = first_row + 1
                station_blend = station_coordinate - first_row
            profile_coordinate = (
                profile_position / profile_step
            ) % profile_cells
            first_column = math.floor(profile_coordinate)
            second_column = (first_column + 1) % profile_cells
            profile_blend = profile_coordinate - first_column
            station_blend = station_blend * station_blend * (
                3.0 - 2.0 * station_blend
            )
            profile_blend = profile_blend * profile_blend * (
                3.0 - 2.0 * profile_blend
            )
            lower = (
                grid[first_row][first_column] * (1.0 - profile_blend)
                + grid[first_row][second_column] * profile_blend
            )
            upper = (
                grid[second_row][first_column] * (1.0 - profile_blend)
                + grid[second_row][second_column] * profile_blend
            )
            return lower * (1.0 - station_blend) + upper * station_blend

        return sample

    corridor_shape_noise = (
        make_distance_noise_field(
            effective_distortion_scale,
            effective_profile_distortion_scale,
        )
        if corridor_distortion > 0.0
        else None
    )

    profile_normals = []
    for index in range(len(profile)):
        previous = profile[(index - 1) % len(profile)]
        following = profile[(index + 1) % len(profile)]
        normal_x = -(following[1] - previous[1])
        normal_z = following[0] - previous[0]
        normal_length = math.hypot(normal_x, normal_z)
        profile_normals.append(
            (normal_x / normal_length, normal_z / normal_length)
        )

    opening_half_span = _opening_half_span(stations, tunnel_width)
    opening_noise_stations = set()
    if openings:
        for station_index, _ in openings:
            for offset in range(-opening_half_span, opening_half_span):
                ring_index = station_index + offset
                if closed:
                    ring_index %= len(stations)
                elif 0 <= ring_index < len(stations):
                    opening_noise_stations.add(ring_index)
                else:
                    continue
                opening_noise_stations.add(ring_index)

    vertices = []
    for station_index, station in enumerate(stations):
        tangent_x, tangent_y, tangent_z = _unit_tangent(
            stations, station_index, closed=closed
        )
        horizontal_length = math.hypot(tangent_x, tangent_y)
        if horizontal_length == 0.0:
            tangent_x, tangent_y, tangent_z = 1.0, 0.0, 0.0
            horizontal_length = 1.0
        lateral_x = -tangent_y / horizontal_length
        lateral_y = tangent_x / horizontal_length
        up_x = -tangent_z * tangent_x / horizontal_length
        up_y = -tangent_z * tangent_y / horizontal_length
        up_z = horizontal_length
        portal_blend = 1.0
        for portal_index in portal_stations or []:
            distance = abs(station_index - portal_index)
            if closed:
                distance = min(distance, len(stations) - distance)
            blend = min(1.0, distance / (SAMPLES_PER_SEGMENT * 1.5))
            blend = blend * blend * (3.0 - 2.0 * blend)
            portal_blend = min(portal_blend, blend)
        end_blend = 1.0
        if not closed:
            for end_index in (0, len(stations) - 1):
                distance = abs(station_index - end_index)
                blend = min(1.0, distance / (SAMPLES_PER_SEGMENT * 3.0))
                blend = blend * blend * (3.0 - 2.0 * blend)
                end_blend = min(end_blend, blend)
        surface_detail_blend = portal_blend * end_blend
        distortion_blend = 1.0
        distortion_fade_radius = SAMPLES_PER_SEGMENT
        for portal_index in portal_stations or []:
            distance = abs(station_index - portal_index)
            if closed:
                distance = min(distance, len(stations) - distance)
            blend = min(1.0, distance / distortion_fade_radius)
            blend = blend * blend * (3.0 - 2.0 * blend)
            distortion_blend = min(distortion_blend, blend)
        if not closed:
            for end_index in (0, len(stations) - 1):
                blend = min(
                    1.0,
                    abs(station_index - end_index) / distortion_fade_radius,
                )
                blend = blend * blend * (3.0 - 2.0 * blend)
                distortion_blend = min(distortion_blend, blend)

        for profile_index, (local_x, local_z) in enumerate(profile):
            portal_x, portal_z = portal_profile[profile_index]
            local_x = portal_x + (local_x - portal_x) * portal_blend
            local_z = portal_z + (local_z - portal_z) * portal_blend
            station_scale, station_height_scale = section_scales[
                station_index
            ]
            scaled_x = local_x * station_scale
            scaled_z = local_z * station_height_scale
            if profile_index in floor_profile_indices:
                floor_factor = math.sin(
                    math.pi * (local_x + half_width) / tunnel_width
                )
                if station_index not in opening_noise_stations:
                    floor_displacement = (
                        (
                            broad_noise(station_index, profile_index) * 0.45
                            + medium_noise(station_index, profile_index) * 0.3
                            + fine_noise(station_index, profile_index) * 0.15
                        )
                        * floor_roughness
                        * min(half_width, tunnel_height)
                        * 0.06
                        * station_scale
                        * surface_detail_blend
                        * floor_factor
                    )
                    scaled_z += floor_displacement
            else:
                floor_relief_blend = min(
                    1.0,
                    max(0.0, local_z / (tunnel_height * 0.3)),
                )
                floor_relief_blend = (
                    floor_relief_blend
                    * floor_relief_blend
                    * (3.0 - 2.0 * floor_relief_blend)
                )
                surface_position = (
                    station.x + lateral_x * scaled_x + up_x * scaled_z,
                    station.y + lateral_y * scaled_x + up_y * scaled_z,
                    station.z + up_z * scaled_z,
                )
                rock_noise = (
                    rock_field.sample(*surface_position)
                    if roughness != 0.0 and surface_detail_blend > 0.0
                    else 0.0
                )
                displacement = (
                    rock_noise
                    * surface_detail_blend
                    * floor_relief_blend
                    * (0.65 if station_index in opening_noise_stations else 1.0)
                    * roughness
                    * (1.4 if profile_index in wall_profile_indices else 1.0)
                    * min(
                        ROCK_FEATURE_SIZE
                        * rock_scale
                        * ROCK_DISPLACEMENT_FRACTION,
                        min(half_width, tunnel_height) * 0.65,
                    )
                    * station_scale
                )
                normal_x, normal_z = profile_normals[profile_index]
                scaled_x += displacement * normal_x
                scaled_z += displacement * normal_z
                bump_noise = 0.0
                if corridor_shape_noise is not None:
                    distortion_noise = corridor_shape_noise(
                        station_distances[station_index],
                        profile_distances[profile_index],
                    )
                    coverage = max(
                        0.0,
                        min(
                            1.0,
                            (distortion_noise - distortion_coverage_threshold)
                            / (1.0 - distortion_coverage_threshold),
                        ),
                    )
                    bump_noise = coverage
                outward_bump = min(
                    bump_noise
                    * distortion_strength
                    * min(half_width, tunnel_height)
                    * 0.6
                    * station_scale
                    * floor_relief_blend
                    * distortion_blend,
                    min(
                        min(half_width, tunnel_height)
                        * maximum_bulge_fraction,
                        effective_profile_distortion_scale
                        * 0.3
                        * distortion_growth,
                        effective_distortion_scale
                        * 0.15
                        * distortion_growth,
                    )
                    * distortion_blend,
                )
                scaled_x += outward_bump * normal_x
                scaled_z += outward_bump * normal_z

            vertices.append(
                (
                    station.x + lateral_x * scaled_x + up_x * scaled_z,
                    station.y + lateral_y * scaled_x + up_y * scaled_z,
                    station.z + up_z * scaled_z,
                )
            )

    ring_size = len(profile)
    opening_faces = {}
    for station_index, side in openings or []:
        profile_indices = (
            right_wall_opening_indices
            if side > 0
            else left_wall_opening_indices
        )
        for offset in range(-opening_half_span, opening_half_span):
            ring_index = station_index + offset
            if closed:
                ring_index %= len(stations)
            elif ring_index < 0 or ring_index >= len(stations) - 1:
                continue
            opening_faces.setdefault(ring_index, set()).update(profile_indices)

    faces = []
    ring_count = len(stations) if closed else len(stations) - 1
    for ring_index in range(ring_count):
        for profile_index in range(ring_size):
            if profile_index in opening_faces.get(ring_index, set()):
                continue
            next_profile_index = (profile_index + 1) % ring_size
            first = ring_index * ring_size + profile_index
            next_ring = ((ring_index + 1) % len(stations)) * ring_size
            faces.append(
                (
                    first,
                    ring_index * ring_size + next_profile_index,
                    next_ring + next_profile_index,
                    next_ring + profile_index,
                )
            )

    return vertices, faces


def _boundary_loops(
    faces: List[Face],
) -> List[List[int]]:
    edge_counts = {}
    adjacency = {}
    for face in faces:
        for index, first in enumerate(face):
            second = face[(index + 1) % len(face)]
            edge = tuple(sorted((first, second)))
            edge_counts[edge] = edge_counts.get(edge, 0) + 1

    for (first, second), count in edge_counts.items():
        if count == 1:
            adjacency.setdefault(first, set()).add(second)
            adjacency.setdefault(second, set()).add(first)

    loops = []
    visited = set()
    for first, neighbors in adjacency.items():
        for second in neighbors:
            edge = tuple(sorted((first, second)))
            if edge in visited:
                continue
            loop = [first]
            previous, current = first, second
            while True:
                visited.add(tuple(sorted((previous, current))))
                if current == loop[0]:
                    break
                loop.append(current)
                candidates = [
                    vertex
                    for vertex in adjacency[current]
                    if vertex != previous
                    and tuple(sorted((current, vertex))) not in visited
                ]
                if not candidates:
                    loop = []
                    break
                previous, current = current, candidates[0]
            if loop:
                loops.append(loop)
    return loops


def _loop_centroid(
    vertices: List[Vector3], loop: List[int]
) -> Vector3:
    return (
        sum(vertices[index][0] for index in loop) / len(loop),
        sum(vertices[index][1] for index in loop) / len(loop),
        sum(vertices[index][2] for index in loop) / len(loop),
    )


def _loop_perimeter_parameters(
    vertices: List[Vector3], loop: List[int]
) -> List[float]:
    distances = [0.0]
    for index in range(len(loop)):
        first = vertices[loop[index]]
        second = vertices[loop[(index + 1) % len(loop)]]
        distances.append(distances[-1] + math.dist(first, second))
    perimeter = distances[-1]
    return [distance / perimeter for distance in distances[:-1]]


def _bridge_boundary_loops(
    vertices: List[Vector3],
    faces: List[Face],
    first_loop: List[int],
    second_loop: List[int],
) -> None:
    if not first_loop or not second_loop:
        raise ValueError("Cannot bridge an empty cave portal boundary.")

    edge_counts = {}
    edge_directions = {}
    for face in faces:
        for index, first in enumerate(face):
            second = face[(index + 1) % len(face)]
            edge = tuple(sorted((first, second)))
            edge_counts[edge] = edge_counts.get(edge, 0) + 1
            edge_directions.setdefault(edge, (first, second))

    def orient_loop(loop, follow_surface_boundary):
        direction = edge_directions.get(tuple(sorted(loop[:2])))
        if direction is None or edge_counts.get(tuple(sorted(loop[:2]))) != 1:
            raise ValueError("Could not orient a cave portal boundary.")
        follows_surface = direction == (loop[0], loop[1])
        if follows_surface != follow_surface_boundary:
            return [loop[0]] + list(reversed(loop[1:]))
        return loop

    first_loop = orient_loop(first_loop, follow_surface_boundary=False)
    second_loop = orient_loop(second_loop, follow_surface_boundary=True)
    first_parameters = _loop_perimeter_parameters(vertices, first_loop)
    best_score = float("inf")
    best_loop = None
    for start_index in range(len(second_loop)):
        ordered_second = [
            second_loop[(start_index + index) % len(second_loop)]
            for index in range(len(second_loop))
        ]
        second_parameters = _loop_perimeter_parameters(vertices, ordered_second)
        score = 0.0
        for index, parameter in enumerate(first_parameters):
            second_index = min(
                range(len(second_parameters)),
                key=lambda candidate: abs(
                    second_parameters[candidate] - parameter
                ),
            )
            score += math.dist(
                vertices[first_loop[index]],
                vertices[ordered_second[second_index]],
            )
        if score < best_score:
            best_score = score
            best_loop = ordered_second

    if best_loop is None:
        raise ValueError("Could not align cave portal boundaries.")
    second_loop = best_loop
    first_parameters.append(1.0)
    second_parameters = _loop_perimeter_parameters(vertices, second_loop)
    second_parameters.append(1.0)
    first_index = 0
    second_index = 0
    while (
        first_index < len(first_loop)
        or second_index < len(second_loop)
    ):
        first_progress = (
            first_parameters[first_index + 1]
            if first_index < len(first_loop)
            else float("inf")
        )
        second_progress = (
            second_parameters[second_index + 1]
            if second_index < len(second_loop)
            else float("inf")
        )
        first_current = first_loop[first_index % len(first_loop)]
        second_current = second_loop[second_index % len(second_loop)]
        if abs(first_progress - second_progress) < 1e-8:
            first_next = first_loop[(first_index + 1) % len(first_loop)]
            second_next = second_loop[(second_index + 1) % len(second_loop)]
            faces.append(
                (first_current, first_next, second_next, second_current)
            )
            first_index += 1
            second_index += 1
        elif first_progress < second_progress:
            first_next = first_loop[(first_index + 1) % len(first_loop)]
            faces.append((first_current, first_next, second_current))
            first_index += 1
        else:
            second_next = second_loop[(second_index + 1) % len(second_loop)]
            faces.append((first_current, second_next, second_current))
            second_index += 1


def build_cave_system_mesh(
    paths: List[CavePath],
    tunnel_width: float,
    tunnel_height: float,
    roughness: float,
    seed: int,
    floor_roughness: float = 0.35,
    rock_scale: float = 1.0,
    corridor_distortion: float = 0.0,
    corridor_distortion_scale: float = 6.0,
    rock_sharpness: float = 1.0,
    relief_fade_stations: Optional[List[List[int]]] = None,
) -> Tuple[List[Vector3], List[Face]]:
    if (
        relief_fade_stations is not None
        and len(relief_fade_stations) != len(paths)
    ):
        raise ValueError(
            "Relief fade station lists must match the cave path count."
        )
    vertices = []
    faces = []
    path_boundary_loops = []
    path_offsets = []
    path_ring_sizes = []
    portal_stations_by_path = [[] for _ in paths]

    for path_index, path in enumerate(paths):
        portal_stations_by_path[path_index].extend(
            station_index for _, station_index in path.attachments
        )
        if relief_fade_stations is not None:
            portal_stations_by_path[path_index].extend(
                relief_fade_stations[path_index]
            )
        for target_path_index, target_station_index, own_station_index in (
            path.connections
        ):
            portal_stations_by_path[path_index].append(own_station_index)
            portal_stations_by_path[target_path_index].append(
                target_station_index
            )

    for path_index, path in enumerate(paths):
        path_vertices, path_faces = build_cave_mesh(
            stations=path.stations,
            tunnel_width=tunnel_width,
            tunnel_height=tunnel_height,
            roughness=roughness,
            seed=seed + path_index * 1597,
            openings=path.openings,
            closed=path.closed,
            portal_stations=portal_stations_by_path[path_index],
            floor_roughness=floor_roughness,
            rock_scale=rock_scale,
            corridor_distortion=corridor_distortion,
            corridor_distortion_scale=corridor_distortion_scale,
            rock_sharpness=rock_sharpness,
        )
        path_offsets.append(len(vertices))
        path_boundary_loops.append(_boundary_loops(path_faces))
        path_ring_sizes.append(len(path_vertices) // len(path.stations))
        vertices.extend(path_vertices)
        faces.extend(
            tuple(index + path_offsets[-1] for index in face)
            for face in path_faces
        )

    if not paths:
        return vertices, faces

    connections = []
    for path_index, path in enumerate(paths):
        connections.extend(
            (0, main_station_index, path_index, path_station_index)
            for main_station_index, path_station_index in path.attachments
        )
        connections.extend(
            (target_path_index, target_station_index, path_index, own_index)
            for target_path_index, target_station_index, own_index
            in path.connections
        )

    used_loops_by_path = [set() for _ in paths]

    def available_portal_loops(path_index, station_index):
        path = paths[path_index]
        ring_size = path_ring_sizes[path_index]
        endpoint_rings = (
            set()
            if path.closed
            else {0, len(path.stations) - 1}
        )
        is_endpoint = station_index in endpoint_rings
        available = []
        for loop_index, loop in enumerate(path_boundary_loops[path_index]):
            if loop_index in used_loops_by_path[path_index]:
                continue
            touched_rings = {vertex // ring_size for vertex in loop}
            is_internal_portal = (
                len(touched_rings) > 1
                and not touched_rings.intersection(endpoint_rings)
            )
            is_end_boundary = (
                is_endpoint
                and len(touched_rings) == 1
                and station_index in touched_rings
            )
            if is_internal_portal or is_end_boundary:
                available.append(loop_index)
        return available

    for connection_index, (
        target_path_index,
        target_station_index,
        source_path_index,
        source_station_index,
    ) in enumerate(connections):
        available_target_loops = available_portal_loops(
            target_path_index, target_station_index
        )
        available_source_loops = available_portal_loops(
            source_path_index, source_station_index
        )
        if not available_target_loops or not available_source_loops:
            raise ValueError(
                "Could not find matching portal boundaries for a cave "
                "connection. Check that the guide junction is inside the "
                "chamber volume."
            )

        target_station = paths[target_path_index].stations[target_station_index]
        source_station = paths[source_path_index].stations[source_station_index]
        target_loop_index = min(
            available_target_loops,
            key=lambda index: math.dist(
                _loop_centroid(
                    vertices,
                    [
                        vertex + path_offsets[target_path_index]
                        for vertex in path_boundary_loops[target_path_index][index]
                    ],
                ),
                target_station[:3],
            ),
        )
        if target_path_index == source_path_index:
            available_source_loops = [
                index
                for index in available_source_loops
                if index != target_loop_index
            ]
            if not available_source_loops:
                raise ValueError(
                    "Could not find two distinct portal boundaries for a "
                    "self-intersecting cave guide."
                )
        source_loop_index = min(
            available_source_loops,
            key=lambda index: math.dist(
                _loop_centroid(
                    vertices,
                    [
                        vertex + path_offsets[source_path_index]
                        for vertex in path_boundary_loops[source_path_index][index]
                    ],
                ),
                source_station[:3],
            ),
        )
        target_loop = [
            vertex + path_offsets[target_path_index]
            for vertex in path_boundary_loops[target_path_index][
                target_loop_index
            ]
        ]
        source_loop = [
            vertex + path_offsets[source_path_index]
            for vertex in path_boundary_loops[source_path_index][
                source_loop_index
            ]
        ]
        _bridge_boundary_loops(
            vertices,
            faces,
            target_loop,
            source_loop,
        )
        used_loops_by_path[target_path_index].add(target_loop_index)
        used_loops_by_path[source_path_index].add(source_loop_index)

    return vertices, faces


def cap_cave_entrances(
    vertices: List[Vector3],
    faces: List[Face],
    paths: List[CavePath],
    tunnel_width: float,
    tunnel_height: Optional[float] = None,
) -> List[Tuple[Vector3, Vector3, float, Vector3]]:
    ring_size = ARCH_SEGMENTS + 2 * WALL_SEGMENTS + FLOOR_SEGMENTS
    boundary_loops = _boundary_loops(faces)
    endpoints = []
    path_offset = 0

    for path_index, path in enumerate(paths):
        path_vertex_end = path_offset + len(path.stations) * ring_size
        path_loops = [
            loop
            for loop in boundary_loops
            if loop
            and all(path_offset <= vertex < path_vertex_end for vertex in loop)
        ]
        attached_indices = {own_index for _, own_index in path.attachments}
        attached_indices.update(
            own_index for _, _, own_index in path.connections
        )
        if path_index == 0:
            for other_path in paths[1:]:
                attached_indices.update(
                    main_index for main_index, _ in other_path.attachments
                )
                attached_indices.update(
                    target_index
                    for target_path_index, target_index, _
                    in other_path.connections
                    if target_path_index == path_index
                )
        open_station_indices = []
        if not path.closed:
            for station_index in (0, len(path.stations) - 1):
                if station_index not in attached_indices:
                    open_station_indices.append(station_index)

        used_loops = set()
        for station_index in open_station_indices:
            station = path.stations[station_index]
            loop_index = min(
                (
                    index
                    for index in range(len(path_loops))
                    if index not in used_loops
                ),
                key=lambda index: math.dist(
                    _loop_centroid(vertices, path_loops[index]),
                    station[:3],
                ),
                default=None,
            )
            if loop_index is None:
                raise ValueError(
                    "Could not find the mesh boundary for a cave entrance."
                )
            loop = path_loops[loop_index]
            if (
                math.dist(_loop_centroid(vertices, loop), station[:3])
                > tunnel_width * station.scale
            ):
                raise ValueError(
                    "Could not match a cave entrance to its mesh boundary."
                )
            center = _loop_centroid(vertices, loop)
            center_index = len(vertices)
            vertices.append(center)
            for index, first in enumerate(loop):
                faces.append(
                    (
                        first,
                        loop[(index + 1) % len(loop)],
                        center_index,
                    )
                )
            used_loops.add(loop_index)
            endpoints.append(
                (
                    station[:3],
                    tuple(
                        component
                        * (-1.0 if station_index == 0 else 1.0)
                        for component in _unit_tangent(
                            path.stations,
                            station_index,
                            closed=path.closed,
                        )
                    ),
                    math.hypot(
                        tunnel_width * station.scale * 0.5,
                        (tunnel_height or tunnel_width)
                        * station.height_scale
                        * 0.5,
                    ),
                    center,
                )
            )

        path_offset = path_vertex_end

    return endpoints


def append_cave_entrance_extension(
    vertices: List[Vector3],
    faces: List[Face],
    start_position: Vector3,
    exterior_position: Vector3,
    outward_direction: Vector3,
    tunnel_width: float,
    tunnel_height: float,
    roughness: float,
    seed: int,
    floor_roughness: float = 0.35,
    rock_scale: float = 1.0,
    corridor_distortion: float = 0.0,
    corridor_distortion_scale: float = 6.0,
    rock_sharpness: float = 1.0,
) -> Tuple[Vector3, Vector3, float, Vector3]:
    direction_length = math.sqrt(
        sum(component * component for component in outward_direction)
    )
    if direction_length <= 1e-8:
        raise ValueError("A cave entrance extension needs a direction.")
    direction = tuple(
        component / direction_length for component in outward_direction
    )
    overlap = max(tunnel_width, tunnel_height)
    inner_position = tuple(
        start_position[axis] - direction[axis] * overlap
        for axis in range(3)
    )
    path = CavePath(
        stations=[
            Station(*inner_position, 1.0, 1.0),
            Station(*exterior_position, 1.0, 1.0),
        ],
        openings=[],
        kind="entrance",
    )
    extension_vertices, extension_faces = build_cave_system_mesh(
        paths=[path],
        tunnel_width=tunnel_width,
        tunnel_height=tunnel_height,
        roughness=roughness,
        seed=seed,
        floor_roughness=floor_roughness,
        rock_scale=rock_scale,
        corridor_distortion=corridor_distortion,
        corridor_distortion_scale=corridor_distortion_scale,
        rock_sharpness=rock_sharpness,
    )
    extension_entrances = cap_cave_entrances(
        extension_vertices,
        extension_faces,
        [path],
        tunnel_width,
        tunnel_height,
    )
    if len(extension_entrances) != 2:
        raise ValueError("Could not build a complete cave entrance extension.")

    vertex_offset = len(vertices)
    vertices.extend(extension_vertices)
    faces.extend(
        tuple(vertex + vertex_offset for vertex in face)
        for face in extension_faces
    )
    return extension_entrances[-1]
