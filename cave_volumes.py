"""Pure-Python chamber-volume and boulder geometry for Cave Crafter."""

import math
import random
from typing import List, Tuple

if __package__:
    from .cave_domain import CavePath, Face, Vector3
    from .cave_paths import _unit_tangent
else:
    from cave_domain import CavePath, Face, Vector3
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
) -> Tuple[List[Vector3], List[Face]]:
    if width <= 0.0 or length <= 0.0 or height <= 0.0:
        raise ValueError("Chamber width, length, and height must be positive.")
    if noise_scale <= 0.0:
        raise ValueError("Room noise scale must be positive.")

    latitude_segments = 32
    longitude_segments = 64
    cap_latitude_index = 3
    shape_distortion = max(0.0, min(shape_distortion, 1.0))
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

    displacement_limit = min(width, length, height) * 0.22 * max(
        0.0, min(roughness, 1.0)
    )
    shape_displacement_limit = (
        min(width, length, height) * 0.28 * shape_distortion
    )
    rock_cell_size = 2.5 * noise_scale
    shape_noise_scale = 6.0 * noise_scale
    rock_centers = {}
    shape_phase = random.Random(seed ^ 0x3C6EF372).uniform(0.0, math.tau)

    def rock_center(cell):
        if cell not in rock_centers:
            cell_seed = (
                seed
                ^ (cell[0] * 73856093)
                ^ (cell[1] * 19349663)
                ^ (cell[2] * 83492791)
            ) & 0xFFFFFFFF
            cell_rng = random.Random(cell_seed)
            rock_centers[cell] = tuple(
                (cell[axis] + cell_rng.uniform(0.25, 0.75))
                * rock_cell_size
                for axis in range(3)
            )
        return rock_centers[cell]

    def rock_shape(x, y, z):
        cell = tuple(
            math.floor(coordinate / rock_cell_size)
            for coordinate in (x, y, z)
        )
        distances = []
        for x_offset in (-1, 0, 1):
            for y_offset in (-1, 0, 1):
                for z_offset in (-1, 0, 1):
                    center = rock_center(
                        (
                            cell[0] + x_offset,
                            cell[1] + y_offset,
                            cell[2] + z_offset,
                        )
                    )
                    distances.append(
                        math.dist((x, y, z), center) / rock_cell_size
                    )
        distances.sort()
        core = max(0.0, 1.0 - distances[0] / 0.82) ** 1.35
        seam = max(0.0, 1.0 - (distances[1] - distances[0]) / 0.22)
        return 0.9 * core - 0.42 * seam

    def shape_noise(x, y, z):
        scale = shape_noise_scale
        return (
            0.6
            * math.sin(1.7 * x / scale + shape_phase)
            * math.cos(1.3 * y / scale - 0.6 * z / scale)
            + 0.4
            * math.sin(1.4 * z / scale + 0.7 * y / scale + shape_phase)
        )

    vertices = []
    rings = []
    for latitude_index in range(
        cap_latitude_index,
        latitude_segments - cap_latitude_index + 1,
    ):
        latitude = (
            -math.pi * 0.5
            + math.pi * latitude_index / latitude_segments
        )
        cos_latitude = math.cos(latitude)
        sin_latitude = math.sin(latitude)
        ring = []
        for longitude_index in range(longitude_segments):
            longitude = math.tau * longitude_index / longitude_segments
            x = half_width * signed_power(cos_latitude) * signed_power(
                math.cos(longitude)
            )
            y = half_length * signed_power(cos_latitude) * signed_power(
                math.sin(longitude)
            )
            z = half_height * signed_power(sin_latitude)
            normal = (
                x / (half_width * half_width),
                y / (half_length * half_length),
                z / (half_height * half_height),
            )
            normal_length = math.sqrt(
                sum(component * component for component in normal)
            )
            if normal_length > 1e-8:
                normal = tuple(component / normal_length for component in normal)
            noise = rock_shape(x, y, z)
            normalized_radius = max(
                abs(x / half_width),
                abs(y / half_length),
                abs(z / half_height),
            )
            distortion_fade = max(0.0, 1.0 - normalized_radius ** 8)
            displacement = (
                noise * displacement_limit
                + shape_noise(x, y, z)
                * shape_displacement_limit
                * distortion_fade
            )
            point = (x, y, z)
            if any(
                abs(point[axis]) >= half_dimensions[axis] * 0.999
                for axis in range(3)
            ):
                displacement = 0.0
            displaced_point = tuple(
                max(
                    -half_dimensions[axis],
                    min(
                        half_dimensions[axis],
                        point[axis] + normal[axis] * displacement,
                    ),
                )
                for axis in range(3)
            )
            ring.append(len(vertices))
            vertices.append(displaced_point)
        rings.append(ring)

    cap_radius = signed_power(
        math.sin(math.pi * cap_latitude_index / latitude_segments)
    )
    cap_grid_segments = longitude_segments // 4
    cap_square_scale = 0.72
    floor_roughness = max(0.0, min(floor_roughness, 1.0))

    def make_cap_grid(z, is_floor):
        half_cap_width = half_width * cap_radius * cap_square_scale
        half_cap_length = half_length * cap_radius * cap_square_scale
        raw_cap_noise = []
        if (is_floor and floor_roughness > 0.0) or not is_floor:
            for x_index in range(cap_grid_segments + 1):
                x = (
                    -half_cap_width
                    + 2.0 * half_cap_width * x_index / cap_grid_segments
                )
                noise_column = []
                for y_index in range(cap_grid_segments + 1):
                    y = (
                        -half_cap_length
                        + 2.0 * half_cap_length * y_index / cap_grid_segments
                    )
                    if is_floor:
                        noise_column.append(
                            0.65 * shape_noise(x, y, z)
                            + 0.35 * rock_shape(x, y, z)
                        )
                    else:
                        noise_column.append(
                            rock_shape(x, y, z) * displacement_limit
                            + shape_noise(x, y, z)
                            * shape_displacement_limit
                        )
                raw_cap_noise.append(noise_column)
        cap_noise_values = [
            noise for column in raw_cap_noise for noise in column
        ]
        cap_noise_min = min(cap_noise_values, default=0.0)
        cap_noise_max = max(cap_noise_values, default=0.0)
        cap_noise_range = max(cap_noise_max - cap_noise_min, 1e-8)
        floor_relief = (
            min(0.45, min(width, length) * 0.04) * floor_roughness
        )
        ceiling_relief = min(
            min(width, length, height) * 0.22,
            displacement_limit + shape_displacement_limit,
        )
        floor_noise_scale = min(
            1.0,
            floor_relief / cap_noise_range,
        )
        ceiling_noise_scale = min(
            1.0,
            ceiling_relief / cap_noise_range,
        )

        grid = []
        for x_index in range(cap_grid_segments + 1):
            x = (
                -half_cap_width
                + 2.0 * half_cap_width * x_index / cap_grid_segments
            )
            column = []
            for y_index in range(cap_grid_segments + 1):
                y = (
                    -half_cap_length
                    + 2.0 * half_cap_length * y_index / cap_grid_segments
                )
                point = (x, y, z)
                if is_floor and floor_roughness > 0.0:
                    noise = raw_cap_noise[x_index][y_index]
                    point = (
                        x,
                        y,
                        z + (noise - cap_noise_min) * floor_noise_scale,
                    )
                elif not is_floor:
                    noise = raw_cap_noise[x_index][y_index]
                    point = (
                        x,
                        y,
                        z + (noise - cap_noise_max) * ceiling_noise_scale,
                    )
                column.append(len(vertices))
                vertices.append(point)
            grid.append(column)

        boundary = []
        for longitude_index in range(longitude_segments):
            shifted_index = (
                longitude_index + cap_grid_segments // 2
            ) % longitude_segments
            side = shifted_index // cap_grid_segments
            offset = shifted_index % cap_grid_segments
            if side == 0:
                grid_x, grid_y = cap_grid_segments, offset
            elif side == 1:
                grid_x, grid_y = cap_grid_segments - offset, cap_grid_segments
            elif side == 2:
                grid_x, grid_y = 0, cap_grid_segments - offset
            else:
                grid_x, grid_y = offset, 0
            boundary.append(grid[grid_x][grid_y])
        return grid, boundary

    south_cap_grid, south_cap_boundary = make_cap_grid(-half_height, True)
    north_cap_grid, north_cap_boundary = make_cap_grid(half_height, False)
    faces = []
    for longitude_index in range(longitude_segments):
        next_longitude = (longitude_index + 1) % longitude_segments
        faces.append(
            (
                south_cap_boundary[longitude_index],
                south_cap_boundary[next_longitude],
                rings[0][next_longitude],
                rings[0][longitude_index],
            )
        )
        faces.append(
            (
                rings[-1][longitude_index],
                rings[-1][next_longitude],
                north_cap_boundary[next_longitude],
                north_cap_boundary[longitude_index],
            )
        )
    for ring_index in range(len(rings) - 1):
        lower = rings[ring_index]
        upper = rings[ring_index + 1]
        for longitude_index in range(longitude_segments):
            next_longitude = (longitude_index + 1) % longitude_segments
            faces.append(
                (
                    lower[longitude_index],
                    lower[next_longitude],
                    upper[next_longitude],
                    upper[longitude_index],
                )
            )
    for x_index in range(cap_grid_segments):
        for y_index in range(cap_grid_segments):
            south_lower_left = south_cap_grid[x_index][y_index]
            south_lower_right = south_cap_grid[x_index + 1][y_index]
            south_upper_right = south_cap_grid[x_index + 1][y_index + 1]
            south_upper_left = south_cap_grid[x_index][y_index + 1]
            faces.append(
                (
                    south_lower_left,
                    south_upper_left,
                    south_upper_right,
                    south_lower_right,
                )
            )
            north_lower_left = north_cap_grid[x_index][y_index]
            north_lower_right = north_cap_grid[x_index + 1][y_index]
            north_upper_right = north_cap_grid[x_index + 1][y_index + 1]
            north_upper_left = north_cap_grid[x_index][y_index + 1]
            faces.append(
                (
                    north_lower_left,
                    north_lower_right,
                    north_upper_right,
                    north_upper_left,
                )
            )

    return [transform(vertex) for vertex in vertices], faces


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
