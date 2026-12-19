"""Pure-Python chamber-volume and boulder geometry for Cave Crafter."""

import math
import random
from typing import List, Optional, Tuple

if __package__:
    from .cave_domain import CavePath, Face, Vector3
    from .cave_noise import (
        MAX_ROCK_SHARPNESS,
        MIN_ROCK_SHARPNESS,
        ROCK_DISPLACEMENT_FRACTION,
        ROCK_FEATURE_SIZE,
        RockNoiseField,
    )
    from .cave_paths import _unit_tangent
else:
    from cave_domain import CavePath, Face, Vector3
    from cave_noise import (
        MAX_ROCK_SHARPNESS,
        MIN_ROCK_SHARPNESS,
        ROCK_DISPLACEMENT_FRACTION,
        ROCK_FEATURE_SIZE,
        RockNoiseField,
    )
    from cave_paths import _unit_tangent


def build_chamber_volume_mesh(
    center: Vector3,
    width: float,
    length: float,
    height: float,
    rotation: Tuple[float, float, float, float] = (1.0, 0.0, 0.0, 0.0),
    roughness: float = 0.0,
    seed: int = 0,
    noise_scale: float = 1.0,
    shape_distortion: float = 0.0,
    floor_roughness: float = 0.35,
    rock_sharpness: float = 1.0,
    noise_fade_points: Optional[List[Tuple[Vector3, float]]] = None,
) -> Tuple[List[Vector3], List[Face]]:
    if width <= 0.0 or length <= 0.0 or height <= 0.0:
        raise ValueError("Chamber width, length, and height must be positive.")
    if noise_scale <= 0.0:
        raise ValueError("Room noise scale must be positive.")
    if noise_fade_points is None:
        noise_fade_points = []
    elif any(radius <= 0.0 for _, radius in noise_fade_points):
        raise ValueError("Room connection fade radii must be positive.")
    if not MIN_ROCK_SHARPNESS <= rock_sharpness <= MAX_ROCK_SHARPNESS:
        raise ValueError(
            f"Rock sharpness must be between {MIN_ROCK_SHARPNESS} and "
            f"{MAX_ROCK_SHARPNESS}."
        )
    shape_distortion = max(0.0, min(shape_distortion, 1.0))
    floor_roughness = max(0.0, min(floor_roughness, 1.0))
    roughness = max(0.0, min(roughness, 1.0))
    exponent = 0.72 + 0.18 * shape_distortion
    half_width = width * 0.5
    half_length = length * 0.5
    half_height = height * 0.5
    half_dimensions = (half_width, half_length, half_height)
    quaternion_length = math.sqrt(sum(component * component for component in rotation))
    if quaternion_length <= 1e-8:
        raise ValueError("Chamber rotation must be a non-zero quaternion.")
    qw, qx, qy, qz = (
        component / quaternion_length for component in rotation
    )

    def signed_power(value: float) -> float:
        return math.copysign(abs(value) ** exponent, value)

    def transform(local: Vector3) -> Vector3:
        x, y, z = local
        twice_cross = (
            2.0 * (qy * z - qz * y),
            2.0 * (qz * x - qx * z),
            2.0 * (qx * y - qy * x),
        )
        rotated = (
            x + qw * twice_cross[0] + qy * twice_cross[2] - qz * twice_cross[1],
            y + qw * twice_cross[1] + qz * twice_cross[0] - qx * twice_cross[2],
            z + qw * twice_cross[2] + qx * twice_cross[1] - qy * twice_cross[0],
        )
        return tuple(center[axis] + rotated[axis] for axis in range(3))

    min_dimension = min(width, length, height)
    feature_size = ROCK_FEATURE_SIZE * noise_scale
    displacement_limit = min(
        feature_size * ROCK_DISPLACEMENT_FRACTION,
        min_dimension * 0.22,
    ) * roughness
    shape_displacement_limit = (
        min(
            min_dimension * 0.28,
            feature_size * 0.5,
        )
        * shape_distortion
    )
    shape_noise_scale = feature_size / 3.0
    shape_phase = random.Random(seed ^ 0x3C6EF372).uniform(0.0, math.tau)
    rock_field = RockNoiseField(noise_scale, seed, rock_sharpness)

    def shape_noise(x, y, z):
        scale = shape_noise_scale
        return (
            0.6
            * math.sin(1.7 * x / scale + shape_phase)
            * math.cos(1.3 * y / scale - 0.6 * z / scale)
            + 0.4
            * math.sin(1.4 * z / scale + 0.7 * y / scale + shape_phase)
        )

    floor_relief = min(0.06, min(width, length) * 0.01)
    target_edge_length = max(0.05, feature_size / 4.0)
    subdivisions = max(
        24,
        min(
            192,
            math.ceil(max(width, length, height) / target_edge_length),
        ),
    )
    if subdivisions % 2:
        subdivisions = min(192, subdivisions + 1)
    vertices = []
    faces = []
    vertex_indices = {}
    face_frames = (
        ((1, 0, 0), (0, 1, 0), (0, 0, 1)),
        ((-1, 0, 0), (0, 0, 1), (0, 1, 0)),
        ((0, 1, 0), (0, 0, 1), (1, 0, 0)),
        ((0, -1, 0), (1, 0, 0), (0, 0, 1)),
        ((0, 0, 1), (1, 0, 0), (0, 1, 0)),
        ((0, 0, -1), (0, 1, 0), (1, 0, 0)),
    )

    def smoothstep(edge0, edge1, value):
        blend = max(0.0, min(1.0, (value - edge0) / (edge1 - edge0)))
        return blend * blend * (3.0 - 2.0 * blend)

    def spherify(cube_point):
        x, y, z = cube_point
        sphere = (
            x * math.sqrt(max(0.0, 1.0 - y * y / 2.0 - z * z / 2.0 + y * y * z * z / 3.0)),
            y * math.sqrt(max(0.0, 1.0 - z * z / 2.0 - x * x / 2.0 + z * z * x * x / 3.0)),
            z * math.sqrt(max(0.0, 1.0 - x * x / 2.0 - y * y / 2.0 + x * x * y * y / 3.0)),
        )
        return sphere

    def add_vertex(key):
        if key in vertex_indices:
            return vertex_indices[key]

        cube_point = tuple(coordinate / subdivisions for coordinate in key)
        sphere_point = spherify(cube_point)
        point = tuple(
            half_dimensions[axis] * signed_power(sphere_point[axis])
            for axis in range(3)
        )
        normal = tuple(
            math.copysign(
                abs(point[axis] / half_dimensions[axis])
                ** (2.0 / exponent - 1.0),
                point[axis],
            )
            / half_dimensions[axis]
            for axis in range(3)
        )
        normal_length = math.sqrt(sum(component * component for component in normal))
        normal = tuple(component / normal_length for component in normal)
        world_point = transform(point)
        floor_blend = (
            smoothstep(0.58, 0.82, -sphere_point[2])
            if sphere_point[2] < 0.0
            else 0.0
        )
        connection_blend = 1.0
        for connection_center, fade_radius in noise_fade_points:
            connection_blend = min(
                connection_blend,
                smoothstep(
                    0.0,
                    fade_radius,
                    math.dist(world_point, connection_center),
                ),
            )
        normalized_radius = max(
            abs(point[axis] / half_dimensions[axis])
            for axis in range(3)
        )
        displacement = 0.0
        if displacement_limit > 0.0 and connection_blend > 0.0:
            displacement += rock_field.sample(*world_point) * displacement_limit
        if shape_displacement_limit > 0.0 and connection_blend > 0.0:
            displacement += (
                shape_noise(*world_point)
                * shape_displacement_limit
                * max(0.0, 1.0 - normalized_radius ** 8)
            )
        displacement *= connection_blend * (1.0 - floor_blend)
        if any(
            abs(point[axis]) >= half_dimensions[axis] * 0.999
            for axis in range(3)
        ):
            displacement = 0.0
        displaced = [
            max(
                -half_dimensions[axis],
                min(
                    half_dimensions[axis],
                    point[axis] + normal[axis] * displacement,
                ),
            )
            for axis in range(3)
        ]
        if floor_blend > 0.0:
            floor_height = -half_height
            if floor_roughness > 0.0 and connection_blend > 0.0:
                floor_noise = (
                    0.8 * shape_noise(*world_point)
                    + 0.2 * rock_field.sample(*world_point)
                )
                floor_height += (
                    floor_relief
                    * floor_roughness
                    * (1.0 + floor_noise)
                    * connection_blend
                )
            if (
                abs(sphere_point[0]) < 1e-8
                and abs(sphere_point[1]) < 1e-8
                and sphere_point[2] < -0.999
            ):
                floor_height = -half_height
            displaced[2] = (
                displaced[2] * (1.0 - floor_blend)
                + floor_height * floor_blend
            )

        vertex_indices[key] = len(vertices)
        vertices.append(transform(tuple(displaced)))
        return vertex_indices[key]

    for normal, axis_u, axis_v in face_frames:
        grid = []
        for u_index in range(subdivisions + 1):
            row = []
            u_offset = 2 * u_index - subdivisions
            for v_index in range(subdivisions + 1):
                v_offset = 2 * v_index - subdivisions
                key = tuple(
                    normal[axis] * subdivisions
                    + axis_u[axis] * u_offset
                    + axis_v[axis] * v_offset
                    for axis in range(3)
                )
                row.append(add_vertex(key))
            grid.append(row)
        for u_index in range(subdivisions):
            for v_index in range(subdivisions):
                faces.append(
                    (
                        grid[u_index][v_index],
                        grid[u_index + 1][v_index],
                        grid[u_index + 1][v_index + 1],
                        grid[u_index][v_index + 1],
                    )
                )

    return vertices, faces


def _icosphere(subdivisions: int = 1) -> Tuple[List[Vector3], List[Tuple[int, int, int]]]:
    golden_ratio = (1.0 + math.sqrt(5.0)) * 0.5
    vertices = [
        (-1.0, golden_ratio, 0.0),
        (1.0, golden_ratio, 0.0),
        (-1.0, -golden_ratio, 0.0),
        (1.0, -golden_ratio, 0.0),
        (0.0, -1.0, golden_ratio),
        (0.0, 1.0, golden_ratio),
        (0.0, -1.0, -golden_ratio),
        (0.0, 1.0, -golden_ratio),
        (golden_ratio, 0.0, -1.0),
        (golden_ratio, 0.0, 1.0),
        (-golden_ratio, 0.0, -1.0),
        (-golden_ratio, 0.0, 1.0),
    ]
    faces = [
        (0, 11, 5),
        (0, 5, 1),
        (0, 1, 7),
        (0, 7, 10),
        (0, 10, 11),
        (1, 5, 9),
        (5, 11, 4),
        (11, 10, 2),
        (10, 7, 6),
        (7, 1, 8),
        (3, 9, 4),
        (3, 4, 2),
        (3, 2, 6),
        (3, 6, 8),
        (3, 8, 9),
        (4, 9, 5),
        (2, 4, 11),
        (6, 2, 10),
        (8, 6, 7),
        (9, 8, 1),
    ]

    def normalize(vector: Vector3) -> Vector3:
        length = math.sqrt(sum(component * component for component in vector))
        return (
            vector[0] / length,
            vector[1] / length,
            vector[2] / length,
        )

    vertices = [normalize(vertex) for vertex in vertices]
    for _ in range(subdivisions):
        midpoint_cache = {}

        def midpoint(first: int, second: int) -> int:
            edge = tuple(sorted((first, second)))
            if edge not in midpoint_cache:
                point = (
                    (vertices[first][0] + vertices[second][0]) * 0.5,
                    (vertices[first][1] + vertices[second][1]) * 0.5,
                    (vertices[first][2] + vertices[second][2]) * 0.5,
                )
                midpoint_cache[edge] = len(vertices)
                vertices.append(normalize(point))
            return midpoint_cache[edge]

        refined = []
        for first, second, third in faces:
            ab = midpoint(first, second)
            bc = midpoint(second, third)
            ca = midpoint(third, first)
            refined.extend(
                (
                    (first, ab, ca),
                    (second, bc, ab),
                    (third, ca, bc),
                    (ab, bc, ca),
                )
            )
        faces = refined

    return vertices, faces


def build_boulder_mesh(
    paths: List[CavePath],
    tunnel_width: float,
    tunnel_height: float,
    boulder_count: int,
    boulder_size: float,
    seed: int,
) -> Tuple[List[Vector3], List[Tuple[int, int, int]]]:
    if boulder_count <= 0:
        return [], []
    if boulder_size <= 0.0:
        raise ValueError("Boulder size must be positive.")
    if tunnel_width <= 0.0 or tunnel_height <= 0.0:
        raise ValueError("Tunnel width and height must be positive.")
    available_paths = [path for path in paths if len(path.stations) > 2]
    if not available_paths:
        return [], []

    unit_vertices, unit_faces = _icosphere(subdivisions=1)
    rng = random.Random(seed ^ 0xB01D3)
    vertices = []
    faces = []
    for _ in range(boulder_count):
        path = rng.choice(available_paths)
        station_index = rng.randint(1, len(path.stations) - 2)
        station = path.stations[station_index]
        tangent_x, tangent_y, _ = _unit_tangent(path.stations, station_index)
        horizontal_length = math.hypot(tangent_x, tangent_y) or 1.0
        tangent_x /= horizontal_length
        tangent_y /= horizontal_length
        lateral_x, lateral_y = -tangent_y, tangent_x

        radius = min(
            boulder_size * rng.uniform(0.65, 1.25),
            tunnel_width * station.scale * 0.24,
            tunnel_height * station.scale * 0.32,
        )
        scale_x = rng.uniform(0.7, 1.4)
        scale_y = rng.uniform(0.7, 1.4)
        scale_z = rng.uniform(0.7, 1.1)
        rotation = rng.uniform(0.0, math.tau)
        cos_rotation, sin_rotation = math.cos(rotation), math.sin(rotation)
        side = rng.choice((-1.0, 1.0))
        half_width = tunnel_width * station.scale * 0.5
        lateral_extent = radius * max(scale_x, scale_y)
        offset = side * max(0.0, half_width - lateral_extent - 0.05)
        center_x = station.x + lateral_x * offset
        center_y = station.y + lateral_y * offset
        center_z = station.z + radius * 0.9
        base_index = len(vertices)

        for x, y, z in unit_vertices:
            local_x = x * radius * scale_x
            local_y = y * radius * scale_y
            rotated_x = local_x * cos_rotation - local_y * sin_rotation
            rotated_y = local_x * sin_rotation + local_y * cos_rotation
            vertices.append(
                (
                    center_x + lateral_x * rotated_x + tangent_x * rotated_y,
                    center_y + lateral_y * rotated_x + tangent_y * rotated_y,
                    center_z + z * radius * scale_z,
                )
            )
        faces.extend(
            tuple(base_index + vertex_index for vertex_index in face)
            for face in unit_faces
        )

    return vertices, faces
