"""Headless compatibility checks for Cave Crafter's current geometry API.

Run from the repository root with:
    python -m unittest discover -s tests -v

Blender registration, UI, datablock, and saved-file checks belong to the
Blender 5.2 validation harness; this module intentionally has no prototype-era
Blender UI or generation assertions.
"""

import hashlib
import importlib
import inspect
import json
import sys
import types
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
for import_path in (str(PROJECT_ROOT), str(PROJECT_ROOT.parent)):
    if import_path not in sys.path:
        sys.path.insert(0, import_path)

import cave_geometry


def _fingerprint(value):
    serialized = json.dumps(value, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest()


def _fixed_case():
    stations = cave_geometry.generate_stations(8, 4.0, 37, 30.0, 2, 2.0)
    vertices, faces = cave_geometry.build_cave_mesh(
        stations, 4.0, 3.0, 0.4, 37
    )
    return stations, vertices, faces


class PublicCompatibilityTests(unittest.TestCase):
    def test_public_symbols_and_domain_fields(self):
        public_names = (
            "ARCH_SEGMENTS",
            "CavePath",
            "Face",
            "FLOOR_SEGMENTS",
            "PORTAL_HEIGHT_SCALE",
            "SAMPLES_PER_SEGMENT",
            "Station",
            "Vector3",
            "WALL_SEGMENTS",
            "append_cave_entrance_extension",
            "build_boulder_mesh",
            "build_cave_mesh",
            "build_cave_system_mesh",
            "build_chamber_volume_mesh",
            "build_guided_cave_paths",
            "cap_cave_entrances",
            "generate_cave_paths",
            "generate_stations",
        )
        for name in public_names:
            with self.subTest(name=name):
                self.assertTrue(hasattr(cave_geometry, name))

        self.assertEqual(
            cave_geometry.Station._fields,
            ("x", "y", "z", "scale", "height_scale"),
        )
        self.assertEqual(
            cave_geometry.Station._field_defaults,
            {"height_scale": 1.0},
        )
        self.assertEqual(
            cave_geometry.CavePath._fields,
            ("stations", "openings", "kind", "closed", "attachments", "connections"),
        )
        self.assertEqual(
            cave_geometry.CavePath._field_defaults,
            {
                "kind": "branch",
                "closed": False,
                "attachments": (),
                "connections": (),
            },
        )

    def test_legacy_route_helper_remains_available_from_facade(self):
        import cave_paths

        self.assertIs(cave_geometry._catmull_rom, cave_paths._catmull_rom)

    def test_route_api_is_available_from_focused_module_and_facade(self):
        import cave_domain
        import cave_paths

        for name in (
            "Station",
            "CavePath",
            "generate_stations",
            "generate_cave_paths",
            "build_guided_cave_paths",
        ):
            with self.subTest(name=name):
                self.assertIs(
                    getattr(cave_geometry, name),
                    getattr(cave_paths, name),
                )
        for name in ("Station", "CavePath"):
            with self.subTest(domain_type=name):
                self.assertIs(
                    getattr(cave_geometry, name),
                    getattr(cave_domain, name),
                )
        self.assertEqual(cave_paths.Station.__module__, "cave_geometry")
        self.assertEqual(cave_paths.CavePath.__module__, "cave_geometry")

    def test_tunnel_and_system_mesh_api_is_available_from_focused_module(self):
        import cave_meshes

        for name in (
            "ARCH_SEGMENTS",
            "FLOOR_SEGMENTS",
            "PORTAL_HEIGHT_SCALE",
            "WALL_SEGMENTS",
            "append_cave_entrance_extension",
            "build_cave_mesh",
            "build_cave_system_mesh",
            "cap_cave_entrances",
        ):
            with self.subTest(name=name):
                self.assertIs(
                    getattr(cave_geometry, name),
                    getattr(cave_meshes, name),
                )

    def test_chamber_and_boulder_apis_are_available_from_focused_module(self):
        import cave_volumes

        for name in (
            "_icosphere",
            "build_boulder_mesh",
            "build_chamber_volume_mesh",
        ):
            with self.subTest(name=name):
                self.assertIs(
                    getattr(cave_geometry, name),
                    getattr(cave_volumes, name),
                )

        unit_vertices, unit_faces = cave_volumes._icosphere()
        self.assertEqual((len(unit_vertices), len(unit_faces)), (42, 80))

        stations = [
            cave_geometry.Station(float(index), 0.0, 0.0, 1.0)
            for index in range(3)
        ]
        path = cave_geometry.CavePath(stations=stations, openings=[])
        args = ([path], 4.0, 3.0, 2, 0.6, 73)
        vertices, faces = cave_geometry.build_boulder_mesh(*args)
        self.assertEqual(
            (len(vertices), len(faces)),
            (2 * len(unit_vertices), 2 * len(unit_faces)),
        )
        self.assertEqual(
            (vertices, faces),
            cave_volumes.build_boulder_mesh(*args),
        )
        self.assertTrue(
            all(
                0 <= vertex_index < len(vertices)
                for face in faces
                for vertex_index in face
            )
        )
        self.assertEqual(
            cave_geometry.build_boulder_mesh([path], 4.0, 3.0, 0, 0.0, 73),
            ([], []),
        )
        with self.assertRaisesRegex(ValueError, "Boulder size must be positive"):
            cave_geometry.build_boulder_mesh([path], 4.0, 3.0, 1, 0.0, 73)

    def test_room_and_tunnel_generators_share_the_rock_noise_field(self):
        import cave_meshes
        import cave_noise
        import cave_volumes

        self.assertIs(cave_meshes.RockNoiseField, cave_noise.RockNoiseField)
        self.assertIs(cave_volumes.RockNoiseField, cave_noise.RockNoiseField)
        self.assertEqual(cave_meshes.ROCK_FEATURE_SIZE, cave_noise.ROCK_FEATURE_SIZE)
        self.assertEqual(cave_volumes.ROCK_FEATURE_SIZE, cave_noise.ROCK_FEATURE_SIZE)

    def test_facade_supports_package_relative_route_module_import(self):
        package_name = "_cave_crafter_import_contract"
        package = types.ModuleType(package_name)
        package.__path__ = [str(PROJECT_ROOT)]
        sys.modules[package_name] = package
        try:
            packaged_geometry = importlib.import_module(
                package_name + ".cave_geometry"
            )
            packaged_paths = importlib.import_module(
                package_name + ".cave_paths"
            )
            packaged_meshes = importlib.import_module(
                package_name + ".cave_meshes"
            )
            packaged_noise = importlib.import_module(
                package_name + ".cave_noise"
            )
            packaged_volumes = importlib.import_module(
                package_name + ".cave_volumes"
            )
            self.assertIs(packaged_geometry.Station, packaged_paths.Station)
            self.assertIs(
                packaged_geometry.build_guided_cave_paths,
                packaged_paths.build_guided_cave_paths,
            )
            for name in (
                "ARCH_SEGMENTS",
                "FLOOR_SEGMENTS",
                "PORTAL_HEIGHT_SCALE",
                "WALL_SEGMENTS",
                "Face",
                "append_cave_entrance_extension",
                "build_cave_mesh",
                "build_cave_system_mesh",
                "cap_cave_entrances",
            ):
                with self.subTest(name=name):
                    self.assertIs(
                        getattr(packaged_geometry, name),
                        getattr(packaged_meshes, name),
                    )
            for name in (
                "_icosphere",
                "build_boulder_mesh",
                "build_chamber_volume_mesh",
            ):
                with self.subTest(name=name):
                    self.assertIs(
                        getattr(packaged_geometry, name),
                        getattr(packaged_volumes, name),
                    )
            self.assertEqual(
                packaged_paths.Station.__module__,
                package_name + ".cave_geometry",
            )
            self.assertEqual(
                packaged_paths.CavePath.__module__,
                package_name + ".cave_geometry",
            )
            self.assertIs(
                packaged_meshes.RockNoiseField,
                packaged_noise.RockNoiseField,
            )
            self.assertIs(
                packaged_volumes.RockNoiseField,
                packaged_noise.RockNoiseField,
            )
        finally:
            for module_name in (
                package_name + ".cave_geometry",
                package_name + ".cave_paths",
                package_name + ".cave_meshes",
                package_name + ".cave_noise",
                package_name + ".cave_volumes",
                package_name,
            ):
                sys.modules.pop(module_name, None)

    def test_public_function_parameter_names_and_defaults(self):
        expected_parameters = {
            "append_cave_entrance_extension": (
                "vertices", "faces", "start_position", "exterior_position",
                "outward_direction", "tunnel_width", "tunnel_height", "roughness",
                "seed", "floor_roughness", "rock_scale", "corridor_distortion",
                "corridor_distortion_scale", "rock_sharpness",
            ),
            "build_boulder_mesh": (
                "paths", "tunnel_width", "tunnel_height", "boulder_count",
                "boulder_size", "seed",
            ),
            "build_cave_mesh": (
                "stations", "tunnel_width", "tunnel_height", "roughness", "seed",
                "arch_segments", "openings", "closed", "portal_stations",
                "floor_roughness", "rock_scale", "corridor_distortion",
                "corridor_distortion_scale", "rock_sharpness",
            ),
            "build_cave_system_mesh": (
                "paths", "tunnel_width", "tunnel_height", "roughness", "seed",
                "floor_roughness", "rock_scale", "corridor_distortion",
                "corridor_distortion_scale", "rock_sharpness",
                "relief_fade_stations",
            ),
            "build_chamber_volume_mesh": (
                "center", "width", "length", "height", "rotation", "roughness",
                "seed", "noise_scale", "shape_distortion",
                "floor_roughness", "rock_sharpness", "noise_fade_points",
            ),
            "build_guided_cave_paths": (
                "main_points", "secondary_guides", "chamber_guides", "tunnel_width",
                "max_slope_degrees", "closed_main_loop",
            ),
            "cap_cave_entrances": (
                "vertices", "faces", "paths", "tunnel_width", "tunnel_height",
            ),
            "generate_cave_paths": (
                "segments", "segment_length", "seed", "turn_angle_degrees",
                "chamber_count", "chamber_scale", "chamber_length",
                "vertical_relief", "max_slope_degrees", "side_passage_count",
                "branch_length", "loop_count", "tunnel_width", "chamber_width_min",
                "chamber_width_max", "chamber_height_min", "chamber_height_max",
                "closed_main_loop",
            ),
            "generate_stations": (
                "segments", "segment_length", "seed", "turn_angle_degrees",
                "chamber_count", "chamber_scale", "samples_per_segment",
                "chamber_length", "vertical_relief", "max_slope_degrees", "start",
                "initial_heading", "start_scale", "chamber_width_min",
                "chamber_width_max", "chamber_height_min", "chamber_height_max",
                "closed_loop", "first_segment_turn_degrees", "start_height_scale",
            ),
        }
        expected_defaults = {
            "append_cave_entrance_extension": {
                "floor_roughness": 0.35,
                "rock_scale": 1.0,
                "corridor_distortion": 0.0,
                "corridor_distortion_scale": 6.0,
                "rock_sharpness": 1.0,
            },
            "build_cave_mesh": {
                "arch_segments": 24,
                "openings": None,
                "closed": False,
                "portal_stations": None,
                "floor_roughness": 0.35,
                "rock_scale": 1.0,
                "corridor_distortion": 0.0,
                "corridor_distortion_scale": 6.0,
                "rock_sharpness": 1.0,
            },
            "build_cave_system_mesh": {
                "floor_roughness": 0.35,
                "rock_scale": 1.0,
                "corridor_distortion": 0.0,
                "corridor_distortion_scale": 6.0,
                "rock_sharpness": 1.0,
                "relief_fade_stations": None,
            },
            "build_chamber_volume_mesh": {
                "rotation": (1.0, 0.0, 0.0, 0.0),
                "roughness": 0.0,
                "seed": 0,
                "noise_scale": 1.0,
                "shape_distortion": 0.0,
                "floor_roughness": 0.35,
                "rock_sharpness": 1.0,
                "noise_fade_points": None,
            },
            "build_guided_cave_paths": {"closed_main_loop": False},
            "cap_cave_entrances": {"tunnel_height": None},
            "generate_cave_paths": {
                "chamber_width_min": None,
                "chamber_width_max": None,
                "chamber_height_min": None,
                "chamber_height_max": None,
                "closed_main_loop": False,
            },
            "generate_stations": {
                "samples_per_segment": 12,
                "chamber_length": 1.5,
                "vertical_relief": 0.0,
                "max_slope_degrees": 12.0,
                "start": (0.0, 0.0, 0.0),
                "initial_heading": 0.0,
                "start_scale": 1.0,
                "chamber_width_min": None,
                "chamber_width_max": None,
                "chamber_height_min": None,
                "chamber_height_max": None,
                "closed_loop": False,
                "first_segment_turn_degrees": None,
                "start_height_scale": 1.0,
            },
        }

        for name, parameter_names in expected_parameters.items():
            with self.subTest(function=name):
                parameters = inspect.signature(
                    getattr(cave_geometry, name)
                ).parameters
                self.assertEqual(tuple(parameters), parameter_names)
                for parameter_name, expected in expected_defaults.get(
                    name, {}
                ).items():
                    self.assertEqual(parameters[parameter_name].default, expected)

    def test_fixed_seed_restored_baseline_counts_and_fingerprints(self):
        stations, vertices, faces = _fixed_case()

        self.assertEqual(
            (len(stations), len(vertices), len(faces)),
            (97, 4656, 4608),
        )
        station_values = [
            [
                round(station.x, 12),
                round(station.y, 12),
                round(station.z, 12),
                round(station.scale, 12),
                round(station.height_scale, 12),
            ]
            for station in stations
        ]
        vertex_values = [
            [round(coordinate, 12) for coordinate in vertex]
            for vertex in vertices
        ]
        self.assertEqual(
            _fingerprint(station_values),
            "f0585140efbad67bc828e87135305250c0105120d7362140b44aa241eeeffba2",
        )
        self.assertEqual(
            _fingerprint([vertex_values, faces]),
            "d69e50f414f8868fe0e80f187d4c3a0f7b20d9523f88cf0fcaf666fd3a3bfe13",
        )

    def test_validation_errors_keep_their_messages(self):
        invalid_routes = (
            (0, 4.0, 37, 30.0, 2, 2.0),
            (8, 4.0, 37, 30.0, 2, 2.0, 0),
        )
        for args in invalid_routes:
            with self.subTest(args=args):
                with self.assertRaises(ValueError) as raised:
                    cave_geometry.generate_stations(*args)
                self.assertEqual(
                    str(raised.exception),
                    "The route must contain at least one segment and sample.",
                )

        stations = cave_geometry.generate_stations(2, 4.0, 37, 0.0, 0, 2.0)
        invalid_meshes = (
            (0.0, 3.0, 24, "Tunnel width and height must be positive."),
            (4.0, -1.0, 24, "Tunnel width and height must be positive."),
            (4.0, 3.0, 3, "The cave arch needs at least four segments."),
        )
        for width, height, arch_segments, message in invalid_meshes:
            with self.subTest(width=width, height=height, arch_segments=arch_segments):
                with self.assertRaises(ValueError) as raised:
                    cave_geometry.build_cave_mesh(
                        stations, width, height, 0.4, 37, arch_segments
                    )
                self.assertEqual(str(raised.exception), message)


if __name__ == "__main__":
    unittest.main(verbosity=2)
