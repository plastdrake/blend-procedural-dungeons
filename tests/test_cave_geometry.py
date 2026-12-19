import math
import unittest
from unittest import mock

from cave_noise import (
    MAX_ROCK_SHARPNESS,
    MIN_ROCK_SHARPNESS,
    ROCK_DISPLACEMENT_FRACTION,
    ROCK_FEATURE_SIZE,
    RockNoiseField,
)
from cave_geometry import (
    ARCH_SEGMENTS,
    CavePath,
    FLOOR_SEGMENTS,
    SAMPLES_PER_SEGMENT,
    Station,
    WALL_SEGMENTS,
    append_cave_entrance_extension,
    build_chamber_volume_mesh,
    build_cave_mesh,
    build_cave_system_mesh,
    build_guided_cave_paths,
    cap_cave_entrances,
    generate_cave_paths,
    generate_stations,
)


def _folded_quad_count(vertices, faces):
    folded = 0
    for face in faces:
        if len(face) != 4:
            continue
        first, second, third, fourth = (
            vertices[index] for index in face
        )
        first_normal = _cross(
            _subtract(second, first),
            _subtract(third, first),
        )
        second_normal = _cross(
            _subtract(third, first),
            _subtract(fourth, first),
        )
        if sum(
            first_normal[axis] * second_normal[axis]
            for axis in range(3)
        ) < 0.0:
            folded += 1
    return folded


def _cross(first, second):
    return (
        first[1] * second[2] - first[2] * second[1],
        first[2] * second[0] - first[0] * second[2],
        first[0] * second[1] - first[1] * second[0],
    )


def _subtract(first, second):
    return tuple(first[axis] - second[axis] for axis in range(3))


class CaveGeometryTests(unittest.TestCase):
    def test_extreme_tunnel_relief_does_not_fold_surface_quads(self):
        stations = generate_stations(8, 5.0, 41, 35.0, 0, 2.0)
        for distortion_scale in (0.25, 14.0):
            with self.subTest(distortion_scale=distortion_scale):
                vertices, faces = build_cave_mesh(
                    stations,
                    tunnel_width=4.0,
                    tunnel_height=3.0,
                    roughness=1.0,
                    seed=41,
                    floor_roughness=0.0,
                    rock_scale=2.07,
                    corridor_distortion=5.0,
                    corridor_distortion_scale=distortion_scale,
                    rock_sharpness=4.0,
                )
                self.assertEqual(_folded_quad_count(vertices, faces), 0)

    def test_curved_chamber_expansion_limits_tunnel_quad_folds(self):
        for seed in (1, 17):
            with self.subTest(seed=seed):
                path = generate_cave_paths(
                    12,
                    5.0,
                    seed,
                    35.0,
                    3,
                    2.2,
                    2.2,
                    6.0,
                    12.0,
                    2,
                    4,
                    1,
                    4.0,
                )[0]
                fold_counts = []
                for distortion in (0.0, 5.0):
                    vertices, faces = build_cave_mesh(
                        path.stations,
                        4.0,
                        3.0,
                        0.89,
                        seed,
                        floor_roughness=0.56,
                        rock_scale=2.07,
                        corridor_distortion=distortion,
                        corridor_distortion_scale=14.0,
                        rock_sharpness=1.43,
                        openings=path.openings,
                        closed=path.closed,
                    )
                    fold_counts.append(_folded_quad_count(vertices, faces))

                self.assertLessEqual(fold_counts[0], 5)
                self.assertLessEqual(fold_counts[1], fold_counts[0] + 1)

    def test_extreme_room_relief_does_not_fold_surface_quads(self):
        vertices, faces = build_chamber_volume_mesh(
            center=(0.0, 0.0, 0.0),
            width=2.0,
            length=2.0,
            height=2.0,
            roughness=1.0,
            noise_scale=0.1,
            shape_distortion=1.0,
            floor_roughness=0.0,
            rock_sharpness=4.0,
        )
        self.assertEqual(_folded_quad_count(vertices, faces), 0)

    def test_chamber_volume_uses_dimensions_and_rotation(self):
        half_root = math.sqrt(0.5)
        vertices, faces = build_chamber_volume_mesh(
            center=(2.0, 3.0, 4.0),
            width=10.0,
            length=6.0,
            height=8.0,
            rotation=(half_root, 0.0, 0.0, half_root),
        )
        bounds = [
            (
                min(vertex[axis] for vertex in vertices),
                max(vertex[axis] for vertex in vertices),
            )
            for axis in range(3)
        ]

        self.assertAlmostEqual(bounds[0][0], -1.0, places=6)
        self.assertAlmostEqual(bounds[0][1], 5.0, places=6)
        self.assertAlmostEqual(bounds[1][0], -2.0, places=6)
        self.assertAlmostEqual(bounds[1][1], 8.0, places=6)
        self.assertAlmostEqual(bounds[2][0], 0.0, places=6)
        self.assertAlmostEqual(bounds[2][1], 8.0, places=6)

        edge_counts = {}
        for face in faces:
            for index, first in enumerate(face):
                second = face[(index + 1) % len(face)]
                edge = tuple(sorted((first, second)))
                edge_counts[edge] = edge_counts.get(edge, 0) + 1
        self.assertTrue(edge_counts)
        self.assertTrue(all(count == 2 for count in edge_counts.values()))
        edge_directions = {}
        for face in faces:
            for index, first in enumerate(face):
                second = face[(index + 1) % len(face)]
                edge_directions.setdefault(
                    tuple(sorted((first, second))), []
                ).append((first, second))
        self.assertTrue(
            all(
                directions[0] == tuple(reversed(directions[1]))
                for directions in edge_directions.values()
            )
        )

    def test_chamber_rockiness_reaches_the_ceiling_cap(self):
        smooth_vertices, _ = build_chamber_volume_mesh(
            center=(0.0, 0.0, 0.0),
            width=10.0,
            length=6.0,
            height=8.0,
            roughness=0.0,
            seed=41,
        )
        rocky_vertices, _ = build_chamber_volume_mesh(
            center=(0.0, 0.0, 0.0),
            width=10.0,
            length=6.0,
            height=8.0,
            roughness=1.0,
            seed=41,
        )
        upper_vertices = [
            index
            for index, vertex in enumerate(smooth_vertices)
            if vertex[2] > 3.0
        ]
        self.assertGreater(
            max(
                math.dist(smooth_vertices[index], rocky_vertices[index])
                for index in upper_vertices
            ),
            0.1,
        )

    def test_chamber_rockiness_stays_within_absolute_dimensions(self):
        vertices, _ = build_chamber_volume_mesh(
            center=(0.0, 0.0, 0.0),
            width=10.0,
            length=6.0,
            height=8.0,
            roughness=1.0,
            seed=41,
        )

        for axis, expected_extent in enumerate((10.0, 6.0, 8.0)):
            coordinates = [vertex[axis] for vertex in vertices]
            self.assertAlmostEqual(
                max(coordinates) - min(coordinates),
                expected_extent,
                places=6,
            )

    def test_chamber_rockiness_uses_tunnel_scale_relief(self):
        smooth_vertices, _ = build_chamber_volume_mesh(
            center=(0.0, 0.0, 0.0),
            width=10.0,
            length=6.0,
            height=8.0,
            roughness=0.0,
            seed=41,
        )
        rocky_vertices, _ = build_chamber_volume_mesh(
            center=(0.0, 0.0, 0.0),
            width=10.0,
            length=6.0,
            height=8.0,
            roughness=1.0,
            seed=41,
        )

        self.assertGreater(
            max(
                math.dist(smooth, rocky)
                for smooth, rocky in zip(smooth_vertices, rocky_vertices)
            ),
            0.2,
        )

    def test_chamber_caps_use_quad_grid_and_floor_can_be_flat(self):
        vertices, faces = build_chamber_volume_mesh(
            center=(0.0, 0.0, 0.0),
            width=10.0,
            length=6.0,
            height=8.0,
            roughness=0.0,
            floor_roughness=0.0,
        )
        bottom_z = min(vertex[2] for vertex in vertices)
        top_z = max(vertex[2] for vertex in vertices)
        bottom_vertices = [
            vertex for vertex in vertices if abs(vertex[2] - bottom_z) < 1e-8
        ]
        top_vertices = [
            vertex for vertex in vertices if abs(vertex[2] - top_z) < 1e-8
        ]

        self.assertGreater(len(bottom_vertices), 100)
        self.assertGreaterEqual(len(top_vertices), 1)
        self.assertTrue(all(len(face) == 4 for face in faces))
        self.assertTrue(all(len(set(face)) == 4 for face in faces))
        self.assertAlmostEqual(
            max(vertex[2] for vertex in bottom_vertices)
            - min(vertex[2] for vertex in bottom_vertices),
            0.0,
            places=6,
        )
        self.assertGreater(
            max(math.hypot(vertex[0], vertex[1]) for vertex in bottom_vertices),
            0.5,
        )
        edge_counts = {}
        for face in faces:
            for index, first in enumerate(face):
                second = face[(index + 1) % len(face)]
                edge = tuple(sorted((first, second)))
                edge_counts[edge] = edge_counts.get(edge, 0) + 1
        self.assertTrue(all(count == 2 for count in edge_counts.values()))

    def test_room_floor_unevenness_is_bounded_and_walkable(self):
        flat_vertices, flat_faces = build_chamber_volume_mesh(
            center=(0.0, 0.0, 0.0),
            width=10.0,
            length=6.0,
            height=8.0,
            roughness=0.0,
            seed=41,
            floor_roughness=0.0,
        )
        uneven_vertices, _ = build_chamber_volume_mesh(
            center=(0.0, 0.0, 0.0),
            width=10.0,
            length=6.0,
            height=8.0,
            roughness=0.0,
            seed=41,
            floor_roughness=1.0,
        )
        walkable_vertices, _ = build_chamber_volume_mesh(
            center=(0.0, 0.0, 0.0),
            width=10.0,
            length=6.0,
            height=8.0,
            roughness=0.0,
            seed=41,
            floor_roughness=0.35,
        )
        flat_floor_indices = {
            index
            for index, vertex in enumerate(flat_vertices)
            if abs(vertex[2] + 4.0) < 1e-8
        }
        floor_differences = [
            abs(uneven_vertices[index][2] - flat_vertices[index][2])
            for index in flat_floor_indices
        ]

        self.assertGreater(max(floor_differences), 0.02)
        self.assertLessEqual(max(floor_differences), 0.12)
        self.assertAlmostEqual(
            min(vertex[2] for vertex in uneven_vertices),
            -4.0,
            places=6,
        )
        floor_edges = set()
        for face in flat_faces:
            for edge_index, first in enumerate(face):
                second = face[(edge_index + 1) % len(face)]
                if first in flat_floor_indices and second in flat_floor_indices:
                    floor_edges.add(tuple(sorted((first, second))))
        max_grade = 0.0
        for first, second in floor_edges:
            horizontal_distance = math.dist(
                walkable_vertices[first][:2],
                walkable_vertices[second][:2],
            )
            if horizontal_distance > 1e-8:
                max_grade = max(
                    max_grade,
                    abs(
                        walkable_vertices[first][2]
                        - walkable_vertices[second][2]
                    )
                    / horizontal_distance,
                )
        self.assertLessEqual(max_grade, math.tan(math.radians(12.0)))

    def test_chamber_noise_scale_changes_rock_feature_size(self):
        fine_vertices, _ = build_chamber_volume_mesh(
            center=(0.0, 0.0, 0.0),
            width=10.0,
            length=6.0,
            height=8.0,
            roughness=1.0,
            seed=41,
            noise_scale=0.5,
        )
        broad_vertices, _ = build_chamber_volume_mesh(
            center=(0.0, 0.0, 0.0),
            width=10.0,
            length=6.0,
            height=8.0,
            roughness=1.0,
            seed=41,
            noise_scale=2.0,
        )

        self.assertGreater(
            max(
                math.dist(fine, broad)
                for fine, broad in zip(fine_vertices, broad_vertices)
            ),
            0.5,
        )
        self.assertGreater(len(fine_vertices), len(broad_vertices))

    def test_chamber_noise_fades_at_tunnel_connections(self):
        smooth_vertices, _ = build_chamber_volume_mesh(
            center=(0.0, 0.0, 0.0),
            width=4.0,
            length=4.0,
            height=4.0,
            roughness=0.0,
            floor_roughness=0.0,
        )
        with mock.patch.object(RockNoiseField, "sample", return_value=1.0):
            rocky_vertices, _ = build_chamber_volume_mesh(
                center=(0.0, 0.0, 0.0),
                width=4.0,
                length=4.0,
                height=4.0,
                roughness=1.0,
                floor_roughness=0.0,
            )
            faded_vertices, _ = build_chamber_volume_mesh(
                center=(0.0, 0.0, 0.0),
                width=4.0,
                length=4.0,
                height=4.0,
                roughness=1.0,
                floor_roughness=0.0,
                noise_fade_points=[((2.0, 0.0, 0.0), 1.0)],
            )

        connection_index = min(
            range(len(smooth_vertices)),
            key=lambda index: math.dist(
                smooth_vertices[index],
                (1.9, 0.5, 0.0),
            ),
        )
        self.assertGreater(
            math.dist(
                smooth_vertices[connection_index],
                rocky_vertices[connection_index],
            ),
            math.dist(
                smooth_vertices[connection_index],
                faded_vertices[connection_index],
            ),
        )

    def test_smooth_geometry_skips_rock_noise_sampling(self):
        stations = [
            Station(float(index), 0.0, 0.0, 1.0)
            for index in range(3)
        ]
        with mock.patch.object(
            RockNoiseField,
            "sample",
            side_effect=AssertionError("Smooth geometry must skip rock noise."),
        ):
            build_chamber_volume_mesh(
                center=(0.0, 0.0, 0.0),
                width=4.0,
                length=4.0,
                height=4.0,
                roughness=0.0,
                floor_roughness=0.0,
            )
            build_cave_mesh(
                stations,
                tunnel_width=4.0,
                tunnel_height=3.0,
                roughness=0.0,
                seed=41,
                floor_roughness=0.0,
            )

    def test_connection_portal_has_no_seed_dependent_rock_displacement(self):
        stations = [
            Station(float(index), 0.0, 0.0, 1.0)
            for index in range(3)
        ]
        with mock.patch.object(RockNoiseField, "sample", return_value=0.9):
            positive_vertices, _ = build_cave_mesh(
                stations,
                tunnel_width=4.0,
                tunnel_height=3.0,
                roughness=1.0,
                seed=41,
                portal_stations=[1],
                floor_roughness=0.0,
            )
        with mock.patch.object(RockNoiseField, "sample", return_value=-0.9):
            negative_vertices, _ = build_cave_mesh(
                stations,
                tunnel_width=4.0,
                tunnel_height=3.0,
                roughness=1.0,
                seed=42,
                portal_stations=[1],
                floor_roughness=0.0,
            )

        ring_size = ARCH_SEGMENTS + 2 * WALL_SEGMENTS + FLOOR_SEGMENTS
        portal_start = ring_size
        self.assertEqual(
            positive_vertices[portal_start : 2 * ring_size],
            negative_vertices[portal_start : 2 * ring_size],
        )

    def test_room_crossings_can_fade_tunnel_relief(self):
        stations = [
            Station(float(index), 0.0, 0.0, 1.0)
            for index in range(3)
        ]
        path = CavePath(
            stations=stations,
            openings=[],
            kind="main",
            closed=False,
            attachments=(),
            connections=(),
        )
        with mock.patch.object(RockNoiseField, "sample", return_value=0.9):
            positive_vertices, _ = build_cave_system_mesh(
                [path],
                4.0,
                3.0,
                1.0,
                41,
                floor_roughness=0.0,
                relief_fade_stations=[[1]],
            )
        with mock.patch.object(RockNoiseField, "sample", return_value=-0.9):
            negative_vertices, _ = build_cave_system_mesh(
                [path],
                4.0,
                3.0,
                1.0,
                42,
                floor_roughness=0.0,
                relief_fade_stations=[[1]],
            )

        ring_size = ARCH_SEGMENTS + 2 * WALL_SEGMENTS + FLOOR_SEGMENTS
        portal_start = ring_size
        self.assertEqual(
            positive_vertices[portal_start : 2 * ring_size],
            negative_vertices[portal_start : 2 * ring_size],
        )

    def test_large_chamber_mesh_resolves_corridor_scale_rock_features(self):
        vertices, faces = build_chamber_volume_mesh(
            center=(0.0, 0.0, 0.0),
            width=32.0,
            length=24.0,
            height=16.0,
            roughness=0.75,
            seed=41,
            noise_scale=1.0,
            shape_distortion=0.0,
            floor_roughness=0.0,
        )
        maximum_edge_length = max(
            math.dist(vertices[first], vertices[second])
            for face in faces
            for index, first in enumerate(face)
            for second in (face[(index + 1) % len(face)],)
        )

        self.assertLessEqual(maximum_edge_length, 0.9)
        smooth_vertices, _ = build_chamber_volume_mesh(
            center=(0.0, 0.0, 0.0),
            width=32.0,
            length=24.0,
            height=16.0,
            roughness=0.0,
            seed=41,
            noise_scale=1.0,
            shape_distortion=0.0,
            floor_roughness=0.0,
        )
        self.assertLessEqual(
            max(
                math.dist(smooth, rocky)
                for smooth, rocky in zip(smooth_vertices, vertices)
            ),
            ROCK_FEATURE_SIZE * ROCK_DISPLACEMENT_FRACTION * 0.75 + 1e-6,
        )

    def test_rock_noise_sharpness_changes_profile_with_bounded_values(self):
        soft_field = RockNoiseField(
            scale=1.0,
            seed=41,
            sharpness=MIN_ROCK_SHARPNESS,
        )
        sharp_field = RockNoiseField(
            scale=1.0,
            seed=41,
            sharpness=MAX_ROCK_SHARPNESS,
        )
        coordinates = [
            (x * 0.25, y * 0.25, z * 0.25)
            for x in range(-8, 9)
            for y in range(-8, 9)
            for z in range(-8, 9)
        ]
        soft_values = [soft_field.sample(*point) for point in coordinates]
        sharp_values = [sharp_field.sample(*point) for point in coordinates]

        self.assertTrue(all(-0.42 <= value <= 0.9 for value in soft_values))
        self.assertTrue(all(-0.42 <= value <= 0.9 for value in sharp_values))
        self.assertGreater(
            max(
                abs(soft - sharp)
                for soft, sharp in zip(soft_values, sharp_values)
            ),
            0.05,
        )

    def test_rock_noise_has_seeded_multiscale_variation(self):
        field = RockNoiseField(scale=1.0, seed=41)
        repeated_field = RockNoiseField(scale=1.0, seed=41)
        values = [
            field.sample(index * 0.1, 0.17, 0.37)
            for index in range(31)
        ]

        self.assertGreater(max(values) - min(values), 0.5)
        self.assertGreaterEqual(
            len(set(round(value, 3) for value in values)),
            25,
        )
        self.assertTrue(all(-0.42 <= value <= 0.9 for value in values))
        self.assertEqual(
            values,
            [
                repeated_field.sample(index * 0.1, 0.17, 0.37)
                for index in range(31)
            ],
        )

    def test_chamber_shape_distortion_changes_outline_not_bounds(self):
        regular_vertices, _ = build_chamber_volume_mesh(
            center=(0.0, 0.0, 0.0),
            width=10.0,
            length=6.0,
            height=8.0,
            seed=41,
            shape_distortion=0.0,
        )
        distorted_vertices, _ = build_chamber_volume_mesh(
            center=(0.0, 0.0, 0.0),
            width=10.0,
            length=6.0,
            height=8.0,
            seed=41,
            shape_distortion=1.0,
        )

        self.assertGreater(
            max(
                math.dist(regular, distorted)
                for regular, distorted in zip(
                    regular_vertices, distorted_vertices
                )
            ),
            0.3,
        )
        for axis, expected_extent in enumerate((10.0, 6.0, 8.0)):
            coordinates = [vertex[axis] for vertex in distorted_vertices]
            self.assertAlmostEqual(
                max(coordinates) - min(coordinates),
                expected_extent,
                places=6,
            )

    def test_tunnel_noise_scale_changes_rock_feature_size(self):
        stations = generate_stations(8, 5.0, 8, 0.0, 0, 2.0)
        small_features, faces = build_cave_mesh(
            stations,
            4.0,
            3.0,
            0.75,
            8,
            floor_roughness=0.0,
            rock_scale=0.5,
        )
        broad_features, broad_faces = build_cave_mesh(
            stations,
            4.0,
            3.0,
            0.75,
            8,
            floor_roughness=0.0,
            rock_scale=2.0,
        )

        self.assertEqual(faces, broad_faces)
        self.assertGreater(
            max(
                math.dist(small, broad)
                for small, broad in zip(small_features, broad_features)
            ),
            0.3,
        )

    def test_corridor_distortion_adds_outward_bulges_without_narrowing(self):
        stations = generate_stations(8, 5.0, 8, 0.0, 0, 2.0)
        regular_vertices, faces = build_cave_mesh(
            stations,
            4.0,
            3.0,
            0.0,
            8,
            floor_roughness=0.0,
        )
        distorted_vertices, distorted_faces = build_cave_mesh(
            stations,
            4.0,
            3.0,
            0.0,
            8,
            floor_roughness=0.0,
            corridor_distortion=1.0,
        )
        ring_size = ARCH_SEGMENTS + 2 * WALL_SEGMENTS + FLOOR_SEGMENTS
        left_wall_index = 1
        right_wall_index = ARCH_SEGMENTS + WALL_SEGMENTS

        self.assertEqual(faces, distorted_faces)
        self.assertGreater(
            max(
                math.dist(regular, distorted)
                for regular, distorted in zip(
                    regular_vertices, distorted_vertices
                )
            ),
            0.15,
        )
        for station_index in range(len(stations)):
            left_y = distorted_vertices[
                station_index * ring_size + left_wall_index
            ][1]
            right_y = distorted_vertices[
                station_index * ring_size + right_wall_index
            ][1]
            self.assertLessEqual(left_y, -2.0 + 1e-6)
            self.assertGreaterEqual(right_y, 2.0 - 1e-6)

    def test_corridor_distortion_amount_can_exceed_one(self):
        stations = generate_stations(8, 5.0, 8, 0.0, 0, 2.0)
        regular, _ = build_cave_mesh(
            stations,
            4.0,
            3.0,
            0.0,
            8,
            floor_roughness=0.0,
        )
        amount_one, _ = build_cave_mesh(
            stations,
            4.0,
            3.0,
            0.0,
            8,
            floor_roughness=0.0,
            corridor_distortion=1.0,
            corridor_distortion_scale=14.0,
        )
        amount_two, _ = build_cave_mesh(
            stations,
            4.0,
            3.0,
            0.0,
            8,
            floor_roughness=0.0,
            corridor_distortion=2.0,
            corridor_distortion_scale=14.0,
        )
        amount_five, _ = build_cave_mesh(
            stations,
            4.0,
            3.0,
            0.0,
            8,
            floor_roughness=0.0,
            corridor_distortion=5.0,
            corridor_distortion_scale=14.0,
        )
        amount_five_default_scale, _ = build_cave_mesh(
            stations,
            4.0,
            3.0,
            0.0,
            8,
            floor_roughness=0.0,
            corridor_distortion=5.0,
        )

        ring_size = ARCH_SEGMENTS + 2 * WALL_SEGMENTS + FLOOR_SEGMENTS
        wall_profile_size = ARCH_SEGMENTS + 2 * WALL_SEGMENTS

        def affected_wall_vertices(vertices):
            return sum(
                math.dist(
                    regular[
                        station_index * ring_size + profile_index
                    ],
                    vertices[station_index * ring_size + profile_index],
                )
                > 0.02
                for station_index in range(len(stations))
                for profile_index in range(wall_profile_size)
            )

        self.assertGreater(
            affected_wall_vertices(amount_five),
            affected_wall_vertices(amount_one),
        )
        self.assertGreater(
            affected_wall_vertices(amount_two),
            affected_wall_vertices(amount_one),
        )
        self.assertLessEqual(
            max(
                math.dist(base, distorted)
                for base, distorted in zip(regular, amount_five)
            ),
            1.0 + 1e-6,
        )
        station_bulges = [
            [
                math.dist(
                    regular[station_index * ring_size + profile_index],
                    amount_five[
                        station_index * ring_size + profile_index
                    ],
                )
                for profile_index in range(wall_profile_size)
            ]
            for station_index in range(len(stations))
        ]
        strongest_local_bulge = max(
            station_bulges,
            key=max,
        )
        largest_bulge = max(strongest_local_bulge)
        self.assertGreater(largest_bulge, 0.5)
        self.assertLess(
            sum(
                displacement > largest_bulge * 0.75
                for displacement in strongest_local_bulge
            ),
            wall_profile_size // 2,
        )
        smaller_scale_bulge = max(
            math.dist(base, distorted)
            for base, distorted in zip(regular, amount_five_default_scale)
        )
        self.assertGreater(
            largest_bulge,
            smaller_scale_bulge + 0.25,
        )

    def test_corridor_distortion_scale_broadens_longitudinal_features(self):
        stations = generate_stations(8, 5.0, 8, 0.0, 0, 2.0)
        regular_vertices, _ = build_cave_mesh(
            stations,
            4.0,
            3.0,
            0.0,
            8,
            floor_roughness=0.0,
        )
        ring_size = ARCH_SEGMENTS + 2 * WALL_SEGMENTS + FLOOR_SEGMENTS
        left_wall_index = 1
        scale_vertices = []
        for distortion_scale in (6.0, 14.0):
            vertices, _ = build_cave_mesh(
                stations,
                4.0,
                3.0,
                0.0,
                8,
                floor_roughness=0.0,
                corridor_distortion=1.0,
                corridor_distortion_scale=distortion_scale,
            )
            scale_vertices.append(vertices)

        def average_adjacent_bump_change(vertices):
            bumps = [
                math.dist(
                    regular_vertices[
                        station_index * ring_size + left_wall_index
                    ],
                    vertices[station_index * ring_size + left_wall_index],
                )
                for station_index in range(len(stations))
            ]
            average_bump = sum(bumps) / len(bumps)
            adjacent_change = sum(
                abs(first - second)
                for first, second in zip(bumps, bumps[1:])
            ) / (len(bumps) - 1)
            return adjacent_change / max(average_bump, 1e-8)

        small_scale_smoothness = average_adjacent_bump_change(scale_vertices[0])
        large_scale_smoothness = average_adjacent_bump_change(scale_vertices[1])
        self.assertLess(large_scale_smoothness, small_scale_smoothness)

    def test_cap_cave_entrances_closes_only_open_route_ends(self):
        paths = build_guided_cave_paths(
            main_points=[(0.0, 0.0, 0.0), (12.0, 0.0, 0.0)],
            secondary_guides=[],
            chamber_guides=[],
            tunnel_width=4.0,
            max_slope_degrees=12.0,
        )
        vertices, faces = build_cave_system_mesh(
            paths, 4.0, 3.0, 0.25, 3
        )

        entrances = cap_cave_entrances(vertices, faces, paths, 4.0)

        self.assertEqual(len(entrances), 2)
        self.assertEqual(entrances[0][1], (-1.0, 0.0, 0.0))
        self.assertEqual(entrances[1][1], (1.0, 0.0, 0.0))
        edge_counts = {}
        for face in faces:
            for index, first in enumerate(face):
                second = face[(index + 1) % len(face)]
                edge = tuple(sorted((first, second)))
                edge_counts[edge] = edge_counts.get(edge, 0) + 1
        self.assertTrue(all(count == 2 for count in edge_counts.values()))

    def test_entrance_extension_is_capped_and_points_outward(self):
        paths = build_guided_cave_paths(
            main_points=[(0.0, 0.0, 0.0), (12.0, 0.0, 0.0)],
            secondary_guides=[],
            chamber_guides=[],
            tunnel_width=4.0,
            max_slope_degrees=12.0,
        )
        vertices, faces = build_cave_system_mesh(
            paths, 4.0, 3.0, 0.0, 3
        )
        entrances = cap_cave_entrances(vertices, faces, paths, 4.0)

        exterior_entrance = append_cave_entrance_extension(
            vertices=vertices,
            faces=faces,
            start_position=entrances[0][0],
            exterior_position=(-8.0, 0.0, 0.0),
            outward_direction=entrances[0][1],
            tunnel_width=4.0,
            tunnel_height=3.0,
            roughness=0.0,
            seed=3,
        )

        self.assertEqual(exterior_entrance[0], (-8.0, 0.0, 0.0))
        self.assertEqual(exterior_entrance[1], (-1.0, 0.0, 0.0))
        edge_counts = {}
        for face in faces:
            for index, first in enumerate(face):
                second = face[(index + 1) % len(face)]
                edge = tuple(sorted((first, second)))
                edge_counts[edge] = edge_counts.get(edge, 0) + 1
        self.assertTrue(all(count == 2 for count in edge_counts.values()))

    def test_seed_repeats_route_and_mesh(self):
        first_stations = generate_stations(8, 4.0, 37, 30.0, 2, 2.0)
        second_stations = generate_stations(8, 4.0, 37, 30.0, 2, 2.0)
        self.assertEqual(first_stations, second_stations)

        first_mesh = build_cave_mesh(first_stations, 4.0, 3.0, 0.4, 37)
        second_mesh = build_cave_mesh(second_stations, 4.0, 3.0, 0.4, 37)
        self.assertEqual(first_mesh, second_mesh)

    def test_mesh_has_open_ends_and_walkable_flat_floor(self):
        stations = generate_stations(3, 5.0, 1, 0.0, 0, 2.0)
        vertices, faces = build_cave_mesh(
            stations, 4.0, 3.0, 0.8, 1, floor_roughness=0.0
        )

        ring_size = ARCH_SEGMENTS + 2 * WALL_SEGMENTS + FLOOR_SEGMENTS
        self.assertEqual(len(vertices), len(stations) * ring_size)
        self.assertEqual(len(faces), (len(stations) - 1) * ring_size)
        for station_index in range(len(stations)):
            floor_left = vertices[station_index * ring_size]
            floor_right = vertices[
                station_index * ring_size + ARCH_SEGMENTS + 2 * WALL_SEGMENTS
            ]
            self.assertEqual(floor_left[2], 0.0)
            self.assertEqual(floor_right[2], 0.0)

    def test_chambers_widen_their_route_sections(self):
        stations = generate_stations(
            12,
            4.0,
            12,
            0.0,
            3,
            2.5,
            chamber_width_min=1.5,
            chamber_width_max=2.5,
            chamber_height_min=1.2,
            chamber_height_max=1.8,
        )
        scales = [station.scale for station in stations]
        height_scales = [station.height_scale for station in stations]

        self.assertGreater(max(scales), 1.5)
        self.assertLess(max(scales), 2.5)
        self.assertGreater(max(height_scales), 1.2)
        self.assertLess(max(height_scales), 1.8)
        self.assertNotEqual(max(scales), max(height_scales))
        self.assertEqual(scales[0], 1.0)
        self.assertEqual(scales[-1], 1.0)

    def test_overlapping_chamber_volumes_accumulate(self):
        paths = build_guided_cave_paths(
            main_points=[
                (0.0, 0.0, 0.0),
                (10.0, 0.0, 0.0),
                (20.0, 0.0, 0.0),
            ],
            secondary_guides=[],
            chamber_guides=[
                ((10.0, 0.0, 0.0), 5.0, 3.0, 2.0),
                ((10.0, 0.0, 0.0), 5.0, 3.0, 2.0),
            ],
            tunnel_width=4.0,
            max_slope_degrees=12.0,
        )

        center_station = min(
            paths[0].stations, key=lambda station: abs(station.x - 10.0)
        )
        self.assertAlmostEqual(center_station.scale, 5.0)
        self.assertAlmostEqual(center_station.height_scale, 3.0)

    def test_chamber_length_controls_blend_extent(self):
        short = generate_stations(
            12, 4.0, 19, 0.0, 1, 2.0, chamber_length=0.5
        )
        long = generate_stations(
            12, 4.0, 19, 0.0, 1, 2.0, chamber_length=2.5
        )

        self.assertGreater(
            sum(station.scale > 1.05 for station in long),
            sum(station.scale > 1.05 for station in short),
        )

    def test_elevation_stays_within_relief_and_maximum_grade(self):
        relief = 7.0
        max_slope = 18.0
        stations = generate_stations(
            16,
            4.0,
            51,
            30.0,
            0,
            2.0,
            vertical_relief=relief,
            max_slope_degrees=max_slope,
        )
        max_grade = math.tan(math.radians(max_slope))

        self.assertGreater(max(station.z for station in stations), 0.0)
        self.assertLessEqual(max(abs(station.z) for station in stations), relief)
        for first, second in zip(stations, stations[1:]):
            horizontal_distance = math.hypot(
                second.x - first.x, second.y - first.y
            )
            grade = abs(second.z - first.z) / horizontal_distance
            self.assertLessEqual(grade, max_grade + 1e-6)

    def test_closed_main_route_has_no_open_end(self):
        stations = generate_stations(
            16,
            4.0,
            8,
            35.0,
            2,
            2.0,
            closed_loop=True,
            vertical_relief=6.0,
            max_slope_degrees=12.0,
        )
        vertices, faces = build_cave_mesh(
            stations, 4.0, 3.0, 0.2, 8, closed=True
        )

        ring_size = ARCH_SEGMENTS + 2 * WALL_SEGMENTS + FLOOR_SEGMENTS
        self.assertEqual(len(stations), 16 * SAMPLES_PER_SEGMENT)
        self.assertEqual(len(faces), len(stations) * ring_size)
        self.assertTrue(
            any(face[0] // ring_size == len(stations) - 1 for face in faces)
        )

    def test_closed_main_route_can_have_clean_side_connections(self):
        paths = generate_cave_paths(
            segments=16,
            segment_length=4.0,
            seed=31,
            turn_angle_degrees=25.0,
            chamber_count=0,
            chamber_scale=2.0,
            chamber_length=2.0,
            vertical_relief=0.0,
            max_slope_degrees=12.0,
            side_passage_count=1,
            branch_length=3,
            loop_count=0,
            tunnel_width=4.0,
            chamber_width_min=1.5,
            chamber_width_max=2.5,
            chamber_height_min=1.2,
            chamber_height_max=1.8,
            closed_main_loop=True,
        )

        self.assertTrue(paths[0].closed)
        branches = [path for path in paths if path.kind == "branch"]
        self.assertEqual(len(branches), 1)
        main_index, branch_index = branches[0].attachments[0]
        self.assertIn(main_index, [index for index, _ in paths[0].openings])
        self.assertAlmostEqual(
            math.dist(
                paths[0].stations[main_index][:3],
                branches[0].stations[branch_index][:3],
            ),
            2.0,
            delta=0.1,
        )
        _, faces = build_cave_system_mesh(paths, 4.0, 3.0, 0.35, 31)
        edge_counts = {}
        for face in faces:
            for index, first in enumerate(face):
                second = face[(index + 1) % len(face)]
                edge = tuple(sorted((first, second)))
                edge_counts[edge] = edge_counts.get(edge, 0) + 1
        self.assertEqual(
            sum(count == 1 for count in edge_counts.values()),
            ARCH_SEGMENTS + 2 * WALL_SEGMENTS + FLOOR_SEGMENTS,
        )

    def test_side_passages_and_loop_connect_to_the_main_route(self):
        paths = generate_cave_paths(
            segments=16,
            segment_length=4.0,
            seed=29,
            turn_angle_degrees=30.0,
            chamber_count=1,
            chamber_scale=2.0,
            chamber_length=1.5,
            vertical_relief=0.0,
            max_slope_degrees=12.0,
            side_passage_count=2,
            branch_length=4,
            loop_count=1,
            tunnel_width=4.0,
            chamber_width_min=1.5,
            chamber_width_max=2.5,
            chamber_height_min=1.2,
            chamber_height_max=1.8,
        )
        main = paths[0]
        branches = [path for path in paths if path.kind == "branch"]
        loops = [path for path in paths if path.kind == "loop"]

        self.assertEqual(len(branches), 2)
        self.assertEqual(len(loops), 1)
        for branch in branches:
            main_index, branch_index = branch.attachments[0]
            self.assertEqual(branch_index, 0)
            self.assertIn(main_index, [index for index, _ in main.openings])
            self.assertAlmostEqual(
                math.dist(main.stations[main_index][:3], branch.stations[0][:3]),
                2.0 * main.stations[main_index].scale,
                delta=0.1,
            )
        loop = loops[0]
        for main_index, loop_index in loop.attachments:
            self.assertAlmostEqual(
                math.dist(main.stations[main_index][:3], loop.stations[loop_index][:3]),
                2.0 * main.stations[main_index].scale,
                delta=0.1,
            )
        self.assertEqual(len(main.openings), 4)

    def test_default_chamber_layout_generates_side_passages(self):
        paths = generate_cave_paths(
            segments=12,
            segment_length=5.0,
            seed=1,
            turn_angle_degrees=35.0,
            chamber_count=3,
            chamber_scale=2.2,
            chamber_length=2.2,
            vertical_relief=6.0,
            max_slope_degrees=12.0,
            side_passage_count=2,
            branch_length=4,
            loop_count=1,
            tunnel_width=4.0,
            chamber_width_min=1.5,
            chamber_width_max=2.5,
            chamber_height_min=1.25,
            chamber_height_max=1.8,
        )

        self.assertGreater(
            sum(path.kind == "branch" for path in paths), 0
        )

    def test_guided_paths_connect_branches_and_apply_chamber_volumes(self):
        paths = build_guided_cave_paths(
            main_points=[
                (0.0, 0.0, 0.0),
                (8.0, 0.0, 0.0),
                (16.0, 0.0, 0.0),
                (24.0, 0.0, 0.0),
            ],
            secondary_guides=[
                (
                    "branch",
                    [(8.0, 0.0, 0.0), (8.0, 5.0, 0.0), (12.0, 8.0, 0.0)],
                )
            ],
            chamber_guides=[
                ((8.0, 0.0, 0.0), 3.0, 2.0, 1.5)
            ],
            tunnel_width=4.0,
            max_slope_degrees=12.0,
        )

        self.assertEqual(len(paths), 2)
        self.assertEqual(paths[1].kind, "branch")
        self.assertEqual(paths[0].openings, [(paths[1].attachments[0][0], 1)])
        self.assertAlmostEqual(paths[0].stations[12].scale, 2.0)
        self.assertAlmostEqual(paths[0].stations[12].height_scale, 1.5)

    def test_guided_loop_connects_both_ends_to_main_passage(self):
        paths = build_guided_cave_paths(
            main_points=[
                (0.0, 0.0, 0.0),
                (8.0, 0.0, 0.0),
                (16.0, 0.0, 0.0),
                (24.0, 0.0, 0.0),
            ],
            secondary_guides=[
                (
                    "loop",
                    [
                        (4.0, 0.0, 0.0),
                        (4.0, 6.0, 0.0),
                        (20.0, 6.0, 0.0),
                        (20.0, 0.0, 0.0),
                    ],
                )
            ],
            chamber_guides=[],
            tunnel_width=4.0,
            max_slope_degrees=12.0,
        )

        self.assertEqual(paths[1].kind, "loop")
        self.assertEqual(len(paths[1].attachments), 2)
        self.assertEqual(len(paths[0].openings), 2)

    def test_loop_crossing_main_path_connects_without_a_chamber_volume(self):
        paths = build_guided_cave_paths(
            main_points=[
                (0.0, 0.0, 0.0),
                (8.0, 0.0, 0.0),
                (16.0, 0.0, 0.0),
                (24.0, 0.0, 0.0),
            ],
            secondary_guides=[
                (
                    "loop",
                    [
                        (4.0, 0.0, 0.0),
                        (4.0, 6.0, 0.0),
                        (12.0, 6.0, 0.0),
                        (12.0, -6.0, 0.0),
                        (20.0, -6.0, 0.0),
                        (20.0, 0.0, 0.0),
                    ],
                )
            ],
            chamber_guides=[],
            tunnel_width=4.0,
            max_slope_degrees=12.0,
        )
        self.assertEqual(len(paths[1].attachments), 2)
        self.assertTrue(
            any(connection[0] == 0 for connection in paths[1].connections)
        )
        self.assertEqual(len(paths[0].openings), 3)

        vertices, faces = build_cave_system_mesh(
            paths, 4.0, 3.0, 0.0, 1, floor_roughness=0.0
        )
        rocky_vertices, rocky_faces = build_cave_system_mesh(
            paths, 4.0, 3.0, 1.0, 1, floor_roughness=0.0
        )
        self.assertEqual(len(rocky_vertices), len(vertices))
        self.assertGreater(
            max(
                math.dist(smooth, rocky)
                for smooth, rocky in zip(vertices, rocky_vertices)
            ),
            0.01,
        )
        rocky_edge_counts = {}
        for face in rocky_faces:
            for index, first in enumerate(face):
                second = face[(index + 1) % len(face)]
                edge = tuple(sorted((first, second)))
                rocky_edge_counts[edge] = rocky_edge_counts.get(edge, 0) + 1
        self.assertEqual(
            sum(count == 1 for count in rocky_edge_counts.values()),
            2 * (ARCH_SEGMENTS + 2 * WALL_SEGMENTS + FLOOR_SEGMENTS),
        )
        self.assertTrue(vertices)
        self.assertTrue(faces)

    def test_transverse_guide_crossing_main_path_connects_without_volume(self):
        main_points = [
            (0.0, 0.0, 0.0),
            (8.0, 0.0, 0.0),
            (16.0, 0.0, 0.0),
            (24.0, 0.0, 0.0),
        ]
        branch_points = [
            (6.0, 0.0, 0.0),
            (6.0, 8.0, 0.0),
            (16.0, 8.0, 0.0),
            (16.0, 0.0, 0.0),
            (16.0, -5.0, 0.0),
        ]
        paths = build_guided_cave_paths(
            main_points,
            [("branch", branch_points)],
            [],
            4.0,
            12.0,
        )
        self.assertEqual(len(paths[1].connections), 1)
        self.assertEqual(paths[1].connections[0][0], 0)
        self.assertEqual(len(paths[0].openings), 2)
        self.assertEqual(len(paths[1].openings), 1)

        vertices, faces = build_cave_system_mesh(
            paths, 4.0, 3.0, 0.0, 1, floor_roughness=0.0
        )
        edge_counts = {}
        for face in faces:
            for index, first in enumerate(face):
                second = face[(index + 1) % len(face)]
                edge = tuple(sorted((first, second)))
                edge_counts[edge] = edge_counts.get(edge, 0) + 1
        self.assertEqual(
            sum(count == 1 for count in edge_counts.values()),
            3 * (ARCH_SEGMENTS + 2 * WALL_SEGMENTS + FLOOR_SEGMENTS),
        )
        self.assertTrue(vertices)

    def test_transverse_guide_near_pass_connects_without_volume(self):
        paths = build_guided_cave_paths(
            main_points=[
                (0.0, 0.0, 0.0),
                (8.0, 0.0, 0.0),
                (16.0, 0.0, 0.0),
                (24.0, 0.0, 0.0),
            ],
            secondary_guides=[
                (
                    "loop",
                    [
                        (6.0, 0.0, 0.0),
                        (6.0, 8.0, 0.0),
                        (12.0, 3.0, 0.0),
                        (18.0, 8.0, 0.0),
                        (20.0, 0.0, 0.0),
                    ],
                )
            ],
            chamber_guides=[],
            tunnel_width=4.0,
            max_slope_degrees=12.0,
        )

        self.assertEqual(len(paths[1].connections), 1)
        target_path, target_index, guide_index = paths[1].connections[0]
        self.assertEqual(target_path, 0)
        contact_distance = math.dist(
            paths[target_path].stations[target_index][:3],
            paths[1].stations[guide_index][:3],
        )
        self.assertGreater(contact_distance, 0.4)
        self.assertLessEqual(contact_distance, 4.0)
        vertices, faces = build_cave_system_mesh(
            paths, 4.0, 3.0, 0.0, 1, floor_roughness=0.0
        )
        edge_counts = {}
        for face in faces:
            for index, first in enumerate(face):
                second = face[(index + 1) % len(face)]
                edge = tuple(sorted((first, second)))
                edge_counts[edge] = edge_counts.get(edge, 0) + 1
        self.assertEqual(
            sum(count == 1 for count in edge_counts.values()),
            2 * (ARCH_SEGMENTS + 2 * WALL_SEGMENTS + FLOOR_SEGMENTS),
        )
        self.assertTrue(vertices)

    def test_chamber_volume_joins_close_non_crossing_paths(self):
        main_points = [
            (0.0, 0.0, 0.0),
            (8.0, 0.0, 0.0),
            (16.0, 0.0, 0.0),
            (24.0, 0.0, 0.0),
        ]
        loop_points = [
            (6.0, 0.0, 0.0),
            (6.0, 2.0, 0.0),
            (20.0, 2.0, 0.0),
            (20.0, 0.0, 0.0),
        ]
        with self.assertRaisesRegex(ValueError, "overlaps another cave section"):
            build_guided_cave_paths(
                main_points, [("loop", loop_points)], [], 4.0, 12.0
            )

        paths = build_guided_cave_paths(
            main_points,
            [("loop", loop_points)],
            [((13.0, 1.0, 0.0), 4.0, 2.0, 1.5)],
            4.0,
            12.0,
        )
        self.assertEqual(len(paths[1].connections), 1)
        self.assertEqual(paths[1].connections[0][0], 0)
        vertices, faces = build_cave_system_mesh(
            paths, 4.0, 3.0, 0.0, 1, floor_roughness=0.0
        )
        self.assertTrue(vertices)
        self.assertTrue(faces)

    def test_near_parallel_loop_without_junction_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "overlaps another cave section"):
            build_guided_cave_paths(
                main_points=[
                    (0.0, 0.0, 0.0),
                    (8.0, 0.0, 0.0),
                    (16.0, 0.0, 0.0),
                    (24.0, 0.0, 0.0),
                ],
                secondary_guides=[
                    (
                        "loop",
                        [
                            (6.0, 0.0, 0.0),
                            (6.0, 2.0, 0.0),
                            (20.0, 2.0, 0.0),
                            (20.0, 0.0, 0.0),
                        ],
                    )
                ],
                chamber_guides=[],
                tunnel_width=4.0,
                max_slope_degrees=12.0,
            )

    def test_chamber_volume_fuses_intersecting_side_passages(self):
        paths = build_guided_cave_paths(
            main_points=[
                (0.0, 0.0, 0.0),
                (10.0, 0.0, 0.0),
                (20.0, 0.0, 0.0),
                (30.0, 0.0, 0.0),
            ],
            secondary_guides=[
                (
                    "branch",
                    [
                        (6.0, 0.0, 0.0),
                        (6.0, 8.0, 0.0),
                        (14.0, 12.0, 0.0),
                        (20.0, 12.0, 0.0),
                    ],
                ),
                (
                    "branch",
                    [
                        (24.0, 0.0, 0.0),
                        (24.0, 8.0, 0.0),
                        (14.0, 12.0, 0.0),
                        (10.0, 18.0, 0.0),
                    ],
                ),
            ],
            chamber_guides=[
                ((14.0, 12.0, 0.0), 4.0, 2.0, 1.5)
            ],
            tunnel_width=4.0,
            max_slope_degrees=12.0,
        )
        self.assertTrue(
            any(connection[0] == 1 for connection in paths[2].connections)
        )
        vertices, faces = build_cave_system_mesh(
            paths, 4.0, 3.0, 0.0, 1, floor_roughness=0.0
        )
        edge_counts = {}
        for face in faces:
            for index, first in enumerate(face):
                second = face[(index + 1) % len(face)]
                edge = tuple(sorted((first, second)))
                edge_counts[edge] = edge_counts.get(edge, 0) + 1
        self.assertEqual(
            sum(count == 1 for count in edge_counts.values()),
            4 * (ARCH_SEGMENTS + 2 * WALL_SEGMENTS + FLOOR_SEGMENTS),
        )
        self.assertTrue(vertices)

    def test_self_crossing_main_path_connects_without_a_volume(self):
        paths = build_guided_cave_paths(
            main_points=[
                (0.0, 0.0, 0.0),
                (6.0, 8.0, 0.0),
                (14.0, 12.0, 0.0),
                (8.0, 12.0, 0.0),
                (14.0, 8.0, 0.0),
                (24.0, 0.0, 0.0),
            ],
            secondary_guides=[],
            chamber_guides=[],
            tunnel_width=4.0,
            max_slope_degrees=12.0,
        )

        self.assertEqual(len(paths[0].connections), 1)
        self.assertEqual(paths[0].connections[0][0], 0)
        self.assertEqual(len(paths[0].openings), 2)

    def test_transverse_self_near_pass_connects_without_a_volume(self):
        paths = build_guided_cave_paths(
            main_points=[
                (-20.0, 0.0, 0.0),
                (-10.0, 0.0, 0.0),
                (0.0, 0.0, 0.0),
                (10.0, 0.0, 0.0),
                (10.0, 10.0, 0.0),
                (0.0, 10.0, 0.0),
                (0.0, 3.0, 0.0),
                (8.0, 10.0, 0.0),
                (20.0, 12.0, 0.0),
                (30.0, 12.0, 0.0),
            ],
            secondary_guides=[],
            chamber_guides=[],
            tunnel_width=4.0,
            max_slope_degrees=12.0,
        )

        self.assertTrue(
            any(
                0.4 < math.dist(
                    paths[0].stations[first_index][:3],
                    paths[0].stations[second_index][:3],
                ) <= 4.25
                for _, first_index, second_index in paths[0].connections
            )
        )
        vertices, faces = build_cave_system_mesh(
            paths, 4.0, 3.0, 0.0, 1, floor_roughness=0.0
        )
        edge_counts = {}
        for face in faces:
            for index, first in enumerate(face):
                second = face[(index + 1) % len(face)]
                edge = tuple(sorted((first, second)))
                edge_counts[edge] = edge_counts.get(edge, 0) + 1
        self.assertEqual(
            sum(count == 1 for count in edge_counts.values()),
            2 * (ARCH_SEGMENTS + 2 * WALL_SEGMENTS + FLOOR_SEGMENTS),
        )
        self.assertTrue(vertices)
        vertices, faces = build_cave_system_mesh(
            paths, 4.0, 3.0, 0.0, 1, floor_roughness=0.0
        )
        edge_counts = {}
        for face in faces:
            for index, first in enumerate(face):
                second = face[(index + 1) % len(face)]
                edge = tuple(sorted((first, second)))
                edge_counts[edge] = edge_counts.get(edge, 0) + 1
        self.assertEqual(
            sum(count == 1 for count in edge_counts.values()),
            2 * (ARCH_SEGMENTS + 2 * WALL_SEGMENTS + FLOOR_SEGMENTS),
        )
        self.assertTrue(vertices)

    def test_self_crossing_side_guide_connects_without_a_volume(self):
        main_points = [
            (0.0, 0.0, 0.0),
            (8.0, 0.0, 0.0),
            (16.0, 0.0, 0.0),
            (24.0, 0.0, 0.0),
        ]
        branch_points = [
            (6.0, 0.0, 0.0),
            (6.0, 8.0, 0.0),
            (14.0, 12.0, 0.0),
            (8.0, 12.0, 0.0),
            (14.0, 8.0, 0.0),
            (20.0, 5.0, 0.0),
        ]
        paths = build_guided_cave_paths(
            main_points,
            [("branch", branch_points)],
            [],
            4.0,
            12.0,
        )
        self.assertEqual(len(paths[1].connections), 1)
        self.assertEqual(paths[1].connections[0][0], 1)
        self.assertEqual(len(paths[1].openings), 2)
        vertices, faces = build_cave_system_mesh(
            paths, 4.0, 3.0, 0.0, 1, floor_roughness=0.0
        )
        edge_counts = {}
        for face in faces:
            for index, first in enumerate(face):
                second = face[(index + 1) % len(face)]
                edge = tuple(sorted((first, second)))
                edge_counts[edge] = edge_counts.get(edge, 0) + 1
        self.assertEqual(
            sum(count == 1 for count in edge_counts.values()),
            3 * (ARCH_SEGMENTS + 2 * WALL_SEGMENTS + FLOOR_SEGMENTS),
        )
        self.assertTrue(vertices)

    def test_junction_portals_are_bridged_into_the_cave_surface(self):
        paths = generate_cave_paths(
            segments=16,
            segment_length=4.0,
            seed=29,
            turn_angle_degrees=30.0,
            chamber_count=1,
            chamber_scale=2.0,
            chamber_length=2.2,
            vertical_relief=0.0,
            max_slope_degrees=12.0,
            side_passage_count=2,
            branch_length=4,
            loop_count=1,
            tunnel_width=4.0,
        )
        vertices, faces = build_cave_system_mesh(paths, 4.0, 3.0, 0.35, 29)
        smooth_vertices, _ = build_cave_system_mesh(
            paths, 4.0, 3.0, 0.0, 29
        )
        self.assertEqual(len(vertices), len(smooth_vertices))
        main_anchor_segments = [
            station_index // SAMPLES_PER_SEGMENT
            for station_index, _ in paths[0].openings
        ]
        self.assertEqual(len(main_anchor_segments), len(set(main_anchor_segments)))
        self.assertTrue(
            all(
                abs(first - second) >= 3
                for index, first in enumerate(main_anchor_segments)
                for second in main_anchor_segments[index + 1 :]
            )
        )

        edge_counts = {}
        edge_directions = {}
        for face in faces:
            for index, first in enumerate(face):
                second = face[(index + 1) % len(face)]
                edge = tuple(sorted((first, second)))
                edge_counts[edge] = edge_counts.get(edge, 0) + 1
                edge_directions.setdefault(edge, []).append((first, second))
        for edge, directions in edge_directions.items():
            self.assertLessEqual(edge_counts[edge], 2)
            if len(directions) == 2:
                self.assertEqual(directions[0], tuple(reversed(directions[1])))
        boundary_edges = [
            edge for edge, count in edge_counts.items() if count == 1
        ]
        boundary_adjacency = {}
        for first, second in boundary_edges:
            boundary_adjacency.setdefault(first, set()).add(second)
            boundary_adjacency.setdefault(second, set()).add(first)

        self.assertTrue(vertices)
        self.assertTrue(faces)
        self.assertTrue(all(len(neighbors) == 2 for neighbors in boundary_adjacency.values()))
        branch_count = sum(path.kind == "branch" for path in paths)
        self.assertEqual(
            len(boundary_edges),
            (2 + branch_count)
            * (ARCH_SEGMENTS + 2 * WALL_SEGMENTS + FLOOR_SEGMENTS),
        )

    def test_narrow_portals_are_stitched_with_long_route_segments(self):
        paths = generate_cave_paths(
            segments=12,
            segment_length=20.0,
            seed=0,
            turn_angle_degrees=35.0,
            chamber_count=0,
            chamber_scale=2.2,
            chamber_length=2.2,
            vertical_relief=0.0,
            max_slope_degrees=12.0,
            side_passage_count=2,
            branch_length=4,
            loop_count=1,
            tunnel_width=1.5,
        )

        vertices, faces = build_cave_system_mesh(paths, 1.5, 3.0, 0.35, 0)

        self.assertGreater(len(paths[0].openings), 0)
        self.assertTrue(vertices)
        self.assertTrue(faces)
        edge_counts = {}
        for face in faces:
            for index, first in enumerate(face):
                second = face[(index + 1) % len(face)]
                edge = tuple(sorted((first, second)))
                edge_counts[edge] = edge_counts.get(edge, 0) + 1
        boundary_edges = sum(count == 1 for count in edge_counts.values())
        branch_count = sum(path.kind == "branch" for path in paths)
        self.assertEqual(
            boundary_edges,
            (2 + branch_count)
            * (ARCH_SEGMENTS + 2 * WALL_SEGMENTS + FLOOR_SEGMENTS),
        )

    def test_openings_create_gaps_in_tunnel_wall(self):
        stations = generate_stations(4, 5.0, 4, 0.0, 0, 2.0)
        _, closed_faces = build_cave_mesh(stations, 4.0, 3.0, 0.0, 4)
        _, opened_faces = build_cave_mesh(
            stations, 4.0, 3.0, 0.0, 4, openings=[(16, 1)]
        )

        self.assertLess(len(opened_faces), len(closed_faces))

    def test_wall_irregularity_adds_broad_shape_without_loose_objects(self):
        stations = generate_stations(8, 5.0, 8, 0.0, 0, 2.0)
        smooth_vertices, _ = build_cave_mesh(
            stations, 4.0, 3.0, 0.0, 8, floor_roughness=0.0
        )
        rough_vertices, _ = build_cave_mesh(
            stations, 4.0, 3.0, 1.0, 8, floor_roughness=0.0
        )
        self.assertNotEqual(smooth_vertices, rough_vertices)
        self.assertEqual(len(smooth_vertices), len(rough_vertices))
        ring_size = ARCH_SEGMENTS + 2 * WALL_SEGMENTS + FLOOR_SEGMENTS
        floor_indices = {0}
        floor_indices.update(
            range(
                ARCH_SEGMENTS + 2 * WALL_SEGMENTS,
                ARCH_SEGMENTS + 2 * WALL_SEGMENTS + FLOOR_SEGMENTS,
            )
        )
        self.assertTrue(
            all(
                rough_vertices[station_index * ring_size + profile_index][2]
                == 0.0
                for station_index in range(len(stations))
                for profile_index in floor_indices
            )
        )
        self.assertGreater(
            max(
                math.dist(smooth, rough)
                for smooth, rough in zip(smooth_vertices, rough_vertices)
            ),
            0.25,
        )
        wall_indices = set(range(1, WALL_SEGMENTS + 1))
        wall_indices.update(
            range(
                ARCH_SEGMENTS + WALL_SEGMENTS,
                ARCH_SEGMENTS + 2 * WALL_SEGMENTS,
            )
        )
        roof_indices = set(
            range(WALL_SEGMENTS + 1, ARCH_SEGMENTS + WALL_SEGMENTS)
        )
        wall_relief = [
            math.dist(
                smooth_vertices[station_index * ring_size + profile_index],
                rough_vertices[station_index * ring_size + profile_index],
            )
            for station_index in range(len(stations))
            for profile_index in wall_indices
        ]
        roof_relief = [
            math.dist(
                smooth_vertices[station_index * ring_size + profile_index],
                rough_vertices[station_index * ring_size + profile_index],
            )
            for station_index in range(len(stations))
            for profile_index in roof_indices
        ]
        self.assertGreater(
            sum(wall_relief) / len(wall_relief),
            sum(roof_relief) / len(roof_relief),
        )
        radial_displacements = []
        for station_index in range(len(stations)):
            for profile_index in range(ring_size):
                if profile_index in floor_indices:
                    continue
                vertex_index = station_index * ring_size + profile_index
                base = smooth_vertices[vertex_index]
                rough = rough_vertices[vertex_index]
                radial_length = math.hypot(base[1], base[2])
                radial_displacements.append(
                    (
                        (rough[1] - base[1]) * base[1]
                        + (rough[2] - base[2]) * base[2]
                    )
                    / radial_length
                )
        self.assertLess(min(radial_displacements), -0.1)
        self.assertGreater(max(radial_displacements), 0.25)

    def test_floor_unevenness_is_separate_and_subtle(self):
        stations = generate_stations(8, 5.0, 8, 15.0, 0, 2.0)
        flat_vertices, _ = build_cave_mesh(
            stations, 4.0, 3.0, 0.75, 8, floor_roughness=0.0
        )
        uneven_vertices, _ = build_cave_mesh(
            stations, 4.0, 3.0, 0.75, 8, floor_roughness=0.8
        )
        ring_size = ARCH_SEGMENTS + 2 * WALL_SEGMENTS + FLOOR_SEGMENTS
        floor_indices = {0}
        floor_indices.update(
            range(
                ARCH_SEGMENTS + 2 * WALL_SEGMENTS,
                ARCH_SEGMENTS + 2 * WALL_SEGMENTS + FLOOR_SEGMENTS,
            )
        )
        floor_differences = [
            abs(
                flat_vertices[station_index * ring_size + profile_index][2]
                - uneven_vertices[station_index * ring_size + profile_index][2]
            )
            for station_index in range(len(stations))
            for profile_index in floor_indices
        ]

        self.assertGreater(max(floor_differences), 0.05)
        self.assertLess(max(floor_differences), 0.35)
        self.assertTrue(
            all(
                flat_vertices[station_index * ring_size + index][2] == 0.0
                for station_index in range(len(stations))
                for index in floor_indices
            )
        )

    def test_seeded_networks_keep_clearance_outside_junctions(self):
        tunnel_width = 4.0
        for seed in (1, 29, 42):
            paths = generate_cave_paths(
                segments=12,
                segment_length=5.0,
                seed=seed,
                turn_angle_degrees=35.0,
                chamber_count=3,
                chamber_scale=2.2,
                chamber_length=1.5,
                vertical_relief=6.0,
                max_slope_degrees=12.0,
                side_passage_count=2,
                branch_length=4,
                loop_count=1,
                tunnel_width=tunnel_width,
            )
            route_data = []
            for path_index, path in enumerate(paths):
                attachments = (
                    [index for index, _ in path.openings]
                    if path_index == 0
                    else [path_index_in_path for _, path_index_in_path in path.attachments]
                )
                distances = [0.0]
                for first, second in zip(path.stations, path.stations[1:]):
                    distances.append(
                        distances[-1] + math.dist(first[:3], second[:3])
                    )
                route_data.append((path.stations, attachments, distances))

            for first_index, first_data in enumerate(route_data):
                first_stations, first_attachments, first_distances = first_data
                first_points = [
                    station
                    for index, station in enumerate(first_stations)
                    if not any(
                        abs(first_distances[index] - first_distances[attachment])
                        <= tunnel_width * 1.5 * first_stations[attachment].scale
                        for attachment in first_attachments
                    )
                ]
                for second_data in route_data[first_index + 1 :]:
                    second_stations, second_attachments, second_distances = second_data
                    second_points = [
                        station
                        for index, station in enumerate(second_stations)
                        if not any(
                            abs(second_distances[index] - second_distances[attachment])
                            <= (
                                tunnel_width
                                * 1.5
                                * second_stations[attachment].scale
                            )
                            for attachment in second_attachments
                        )
                    ]
                    for first in first_points:
                        for second in second_points:
                            clearance = (
                                tunnel_width
                                * 0.5
                                * (first.scale + second.scale)
                                + 0.25
                            )
                            self.assertGreaterEqual(
                                math.dist(first[:3], second[:3]),
                                clearance - 1e-6,
                                "Generated passage centerlines overlap outside a junction",
                            )


if __name__ == "__main__":
    unittest.main()
