import unittest

from cave_geometry import build_cave_mesh, generate_stations


class CaveGeometryTests(unittest.TestCase):
    def test_seed_repeats_route_and_mesh(self):
        first_stations = generate_stations(8, 4.0, 37, 30.0, 2, 2.0)
        second_stations = generate_stations(8, 4.0, 37, 30.0, 2, 2.0)
        self.assertEqual(first_stations, second_stations)

        first_mesh = build_cave_mesh(first_stations, 4.0, 3.0, 0.4, 37)
        second_mesh = build_cave_mesh(second_stations, 4.0, 3.0, 0.4, 37)
        self.assertEqual(first_mesh, second_mesh)

    def test_mesh_has_open_ends_and_walkable_flat_floor(self):
        stations = generate_stations(3, 5.0, 1, 0.0, 0, 2.0)
        vertices, faces = build_cave_mesh(stations, 4.0, 3.0, 0.8, 1)

        ring_size = 19
        self.assertEqual(len(vertices), len(stations) * ring_size)
        self.assertEqual(len(faces), (len(stations) - 1) * ring_size)
        for station_index in range(len(stations)):
            floor_left = vertices[station_index * ring_size]
            floor_right = vertices[station_index * ring_size + ring_size - 1]
            self.assertEqual(floor_left[2], 0.0)
            self.assertEqual(floor_right[2], 0.0)

    def test_chambers_widen_their_route_sections(self):
        stations = generate_stations(8, 4.0, 12, 0.0, 2, 2.5)
        scales = [station.scale for station in stations]

        self.assertGreater(max(scales), 1.0)
        self.assertEqual(scales[0], 1.0)
        self.assertEqual(scales[-1], 1.0)


if __name__ == "__main__":
    unittest.main()
