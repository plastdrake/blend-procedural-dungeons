"""Pure-Python mesh generation for Cave Crafter."""

import math
import random
from typing import List, NamedTuple, Tuple


class Station(NamedTuple):
    x: float
    y: float
    scale: float


def _catmull_rom(p0: float, p1: float, p2: float, p3: float, t: float) -> float:
    return 0.5 * (
        2.0 * p1
        + (-p0 + p2) * t
        + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t * t
        + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t * t * t
    )


def generate_stations(
    segments: int,
    segment_length: float,
    seed: int,
    turn_angle_degrees: float,
    chamber_count: int,
    chamber_scale: float,
    samples_per_segment: int = 8,
) -> List[Station]:
    if segments < 1 or samples_per_segment < 1:
        raise ValueError("The route must contain at least one segment and sample.")

    rng = random.Random(seed)
    points = [(0.0, 0.0) for _ in range(segments + 1)]
    heading = 0.0
    turn_limit = math.radians(turn_angle_degrees)
    for index in range(1, segments + 1):
        heading += rng.uniform(-turn_limit, turn_limit)
        previous_x, previous_y = points[index - 1]
        points[index] = (
            previous_x + math.cos(heading) * segment_length,
            previous_y + math.sin(heading) * segment_length,
        )

    scales = [1.0] * (segments + 1)
    chamber_slots = list(range(1, segments))
    selected_chambers = rng.sample(
        chamber_slots, min(max(chamber_count, 0), len(chamber_slots))
    )
    for index in selected_chambers:
        scales[index] = chamber_scale

    stations = []
    for segment_index in range(segments):
        p0 = points[max(0, segment_index - 1)]
        p1 = points[segment_index]
        p2 = points[segment_index + 1]
        p3 = points[min(segments, segment_index + 2)]
        scale_start = scales[segment_index]
        scale_end = scales[segment_index + 1]

        for sample_index in range(samples_per_segment):
            t = sample_index / samples_per_segment
            smooth_t = t * t * (3.0 - 2.0 * t)
            stations.append(
                Station(
                    _catmull_rom(p0[0], p1[0], p2[0], p3[0], t),
                    _catmull_rom(p0[1], p1[1], p2[1], p3[1], t),
                    scale_start + (scale_end - scale_start) * smooth_t,
                )
            )

    stations.append(Station(points[-1][0], points[-1][1], scales[-1]))
    return stations


def build_cave_mesh(
    stations: List[Station],
    tunnel_width: float,
    tunnel_height: float,
    roughness: float,
    seed: int,
    arch_segments: int = 16,
) -> Tuple[List[Tuple[float, float, float]], List[Tuple[int, int, int, int]]]:
    if tunnel_width <= 0.0 or tunnel_height <= 0.0:
        raise ValueError("Tunnel width and height must be positive.")
    if arch_segments < 4:
        raise ValueError("The cave arch needs at least four segments.")

    half_width = tunnel_width * 0.5
    shoulder_height = tunnel_height * 0.42
    profile = [(-half_width, 0.0), (-half_width, shoulder_height)]
    for index in range(1, arch_segments):
        angle = math.pi * (1.0 - index / arch_segments)
        profile.append(
            (
                half_width * math.cos(angle),
                shoulder_height
                + (tunnel_height - shoulder_height) * math.sin(angle),
            )
        )
    profile.extend(((half_width, shoulder_height), (half_width, 0.0)))

    rng = random.Random(seed ^ 0x5EEDC0DE)
    vertices = []
    for station_index, station in enumerate(stations):
        previous = stations[max(0, station_index - 1)]
        following = stations[min(len(stations) - 1, station_index + 1)]
        tangent_x = following.x - previous.x
        tangent_y = following.y - previous.y
        tangent_length = math.hypot(tangent_x, tangent_y)
        if tangent_length == 0.0:
            tangent_x, tangent_y = 1.0, 0.0
        else:
            tangent_x /= tangent_length
            tangent_y /= tangent_length
        normal_x, normal_y = -tangent_y, tangent_x

        for profile_index, (local_x, local_z) in enumerate(profile):
            scaled_x = local_x * station.scale
            scaled_z = local_z * station.scale
            if profile_index not in (0, len(profile) - 1):
                displacement = (
                    rng.uniform(-1.0, 1.0)
                    * roughness
                    * min(half_width, tunnel_height)
                    * 0.2
                    * station.scale
                )
                scaled_x += displacement * rng.uniform(-0.65, 0.65)
                scaled_z += displacement

            vertices.append(
                (
                    station.x + normal_x * scaled_x,
                    station.y + normal_y * scaled_x,
                    scaled_z,
                )
            )

    ring_size = len(profile)
    faces = []
    for ring_index in range(len(stations) - 1):
        for profile_index in range(ring_size):
            next_profile_index = (profile_index + 1) % ring_size
            first = ring_index * ring_size + profile_index
            next_ring = (ring_index + 1) * ring_size
            faces.append(
                (
                    first,
                    ring_index * ring_size + next_profile_index,
                    next_ring + next_profile_index,
                    next_ring + profile_index,
                )
            )

    return vertices, faces
