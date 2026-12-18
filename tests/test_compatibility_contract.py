"""Focused tests for Cave Crafter's public and Blender compatibility surface.

Run the pure-Python contract checks with:
    python -m unittest discover -s tests -v

The Blender integration checks in this module are enabled when run by
Blender's bundled Python, for example:
    blender --background --python tests/test_compatibility_contract.py
"""

import hashlib
import importlib
import inspect
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import List, Tuple

from cave_geometry import Station, build_cave_mesh, generate_stations


def _fingerprint(value):
    serialized = json.dumps(value, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest()


def _fixed_case():
    stations = generate_stations(8, 4.0, 37, 30.0, 2, 2.0)
    vertices, faces = build_cave_mesh(stations, 4.0, 3.0, 0.4, 37)
    return stations, vertices, faces


class PublicCompatibilityTests(unittest.TestCase):
    def test_public_imports_and_signatures(self):
        self.assertEqual(Station._fields, ("x", "y", "scale"))

        station_signature = inspect.signature(generate_stations)
        self.assertEqual(
            tuple(station_signature.parameters),
            (
                "segments",
                "segment_length",
                "seed",
                "turn_angle_degrees",
                "chamber_count",
                "chamber_scale",
                "samples_per_segment",
            ),
        )
        self.assertEqual(
            station_signature.parameters["samples_per_segment"].default, 8
        )
        self.assertEqual(
            generate_stations.__annotations__,
            {
                "segments": int,
                "segment_length": float,
                "seed": int,
                "turn_angle_degrees": float,
                "chamber_count": int,
                "chamber_scale": float,
                "samples_per_segment": int,
                "return": List[Station],
            },
        )

        mesh_signature = inspect.signature(build_cave_mesh)
        self.assertEqual(
            tuple(mesh_signature.parameters),
            (
                "stations",
                "tunnel_width",
                "tunnel_height",
                "roughness",
                "seed",
                "arch_segments",
            ),
        )
        self.assertEqual(mesh_signature.parameters["arch_segments"].default, 16)
        self.assertEqual(
            build_cave_mesh.__annotations__,
            {
                "stations": List[Station],
                "tunnel_width": float,
                "tunnel_height": float,
                "roughness": float,
                "seed": int,
                "arch_segments": int,
                "return": Tuple[
                    List[Tuple[float, float, float]],
                    List[Tuple[int, int, int, int]],
                ],
            },
        )

    def test_fixed_seed_baseline_counts_and_fingerprints(self):
        stations, vertices, faces = _fixed_case()

        self.assertEqual((len(stations), len(vertices), len(faces)), (65, 1235, 1216))
        station_values = [
            [round(station.x, 12), round(station.y, 12), round(station.scale, 12)]
            for station in stations
        ]
        vertex_values = [
            [round(coordinate, 12) for coordinate in vertex] for vertex in vertices
        ]
        self.assertEqual(
            _fingerprint(station_values),
            "072f6f2fcd4a7b2ce031635b10710c2fddb3a2b835d41bcbe29011f2d8c6a483",
        )
        self.assertEqual(
            _fingerprint([vertex_values, faces]),
            "f3fe44c1db78979d919d15686fe4dc9d3fb4a7ebf081c537e82d248c535da8a1",
        )

    def test_validation_errors_keep_their_messages(self):
        invalid_routes = (
            (0, 4.0, 37, 30.0, 2, 2.0),
            (8, 4.0, 37, 30.0, 2, 2.0, 0),
        )
        for args in invalid_routes:
            with self.subTest(args=args):
                with self.assertRaises(ValueError) as raised:
                    generate_stations(*args)
                self.assertEqual(
                    str(raised.exception),
                    "The route must contain at least one segment and sample.",
                )

        stations = generate_stations(2, 4.0, 37, 0.0, 0, 2.0)
        invalid_meshes = (
            ((stations, 0.0, 3.0, 0.4, 37), "Tunnel width and height must be positive."),
            ((stations, 4.0, -1.0, 0.4, 37), "Tunnel width and height must be positive."),
            ((stations, 4.0, 3.0, 0.4, 37, 3), "The cave arch needs at least four segments."),
        )
        for args, message in invalid_meshes:
            with self.subTest(args=args[1:]):
                with self.assertRaises(ValueError) as raised:
                    build_cave_mesh(*args)
                self.assertEqual(str(raised.exception), message)


try:
    import bpy
except ImportError:
    bpy = None


@unittest.skipIf(bpy is None, "Blender integration checks require bpy")
class BlenderCompatibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        project_root = Path(__file__).resolve().parents[1]
        cls.project_parent = str(project_root.parent)
        cls.added_project_parent = cls.project_parent not in sys.path
        if cls.added_project_parent:
            sys.path.insert(0, cls.project_parent)
        cls.addon = importlib.import_module(project_root.name)
        cls.addon.register()

    @classmethod
    def tearDownClass(cls):
        cls.addon.unregister()
        if cls.added_project_parent:
            sys.path.remove(cls.project_parent)

    def setUp(self):
        for obj in list(bpy.data.objects):
            if obj.get("cavecrafter_generated", False):
                bpy.data.objects.remove(obj, do_unlink=True)
        for collection in list(bpy.data.collections):
            if collection.name.startswith("Cave System"):
                bpy.data.collections.remove(collection, do_unlink=True)
        for mesh in list(bpy.data.meshes):
            if mesh.name.startswith("Cave System Mesh") and mesh.users == 0:
                bpy.data.meshes.remove(mesh)
        for material in list(bpy.data.materials):
            if material.name.startswith("Cave Rock") and material.users == 0:
                bpy.data.materials.remove(material)

    def _assert_property(
        self,
        identifier,
        label,
        description,
        default,
        minimum,
        maximum,
        subtype="NONE",
    ):
        prop = self.addon.CAVECRAFTER_PG_settings.bl_rna.properties[identifier]
        self.assertEqual(prop.name, label)
        self.assertEqual(prop.description, description)
        self.assertEqual(prop.type, "INT" if isinstance(default, int) else "FLOAT")
        if isinstance(default, float):
            self.assertAlmostEqual(prop.default, default)
            self.assertAlmostEqual(prop.hard_min, minimum)
        else:
            self.assertEqual(prop.default, default)
            self.assertEqual(prop.hard_min, minimum)
        if maximum is not None:
            if isinstance(maximum, float):
                self.assertAlmostEqual(prop.hard_max, maximum)
            else:
                self.assertEqual(prop.hard_max, maximum)
        self.assertEqual(prop.subtype, subtype)

    def test_registration_properties_panel_and_draw_order(self):
        self.assertTrue(hasattr(bpy.types.Scene, "cavecrafter_settings"))
        self.assertIs(self.addon.generate_stations, generate_stations)
        self.assertIs(self.addon.build_cave_mesh, build_cave_mesh)
        self._assert_property(
            "seed", "Seed", "Repeatable random seed for the cave layout", 1, 0, None
        )
        self._assert_property(
            "segments", "Segments", "Number of route sections", 12, 3, 64
        )
        self._assert_property(
            "segment_length",
            "Segment Length",
            "Average distance between route points",
            5.0,
            1.0,
            20.0,
            "DISTANCE",
        )
        self._assert_property(
            "turn_angle",
            "Turn Angle",
            "Maximum random turn between route sections",
            35.0,
            0.0,
            90.0,
        )
        self._assert_property(
            "tunnel_width",
            "Tunnel Width",
            "Walkable passage width",
            4.0,
            1.5,
            12.0,
            "DISTANCE",
        )
        self._assert_property(
            "tunnel_height",
            "Tunnel Height",
            "Height from the floor to the cave ceiling",
            3.0,
            1.5,
            10.0,
            "DISTANCE",
        )
        self._assert_property(
            "chamber_count",
            "Chambers",
            "Number of widened sections along the route",
            3,
            0,
            20,
        )
        self._assert_property(
            "chamber_scale",
            "Chamber Scale",
            "Width and height multiplier for chamber sections",
            2.2,
            1.2,
            4.0,
        )
        self._assert_property(
            "roughness",
            "Rockiness",
            "Amount of rocky variation in the walls and ceiling",
            0.45,
            0.0,
            1.0,
        )

        operator = self.addon.CAVECRAFTER_OT_generate
        self.assertEqual(operator.bl_idname, "mesh.cavecrafter_generate")
        self.assertEqual(operator.bl_label, "Generate Cave System")
        self.assertEqual(
            operator.bl_description,
            "Create a winding cave passage with wider chambers",
        )
        self.assertEqual(set(operator.bl_options), {"REGISTER", "UNDO"})

        panel = self.addon.CAVECRAFTER_PT_panel
        self.assertEqual(panel.bl_idname, "CAVECRAFTER_PT_panel")
        self.assertEqual(panel.bl_label, "Cave Crafter")
        self.assertEqual(panel.bl_space_type, "VIEW_3D")
        self.assertEqual(panel.bl_region_type, "UI")
        self.assertEqual(panel.bl_category, "Cave Crafter")

        calls = []

        class FakeLayout:
            def prop(self, settings, identifier):
                calls.append(("prop", identifier))

            def separator(self):
                calls.append(("separator",))

            def label(self, text):
                calls.append(("label", text))

            def operator(self, identifier, icon=None):
                calls.append(("operator", identifier, icon))

        class FakePanel:
            layout = FakeLayout()

        panel.draw(FakePanel(), type("Context", (), {"scene": bpy.context.scene})())
        self.assertEqual(
            calls,
            [
                ("prop", "seed"),
                ("separator",),
                ("label", "Passage"),
                ("prop", "segments"),
                ("prop", "segment_length"),
                ("prop", "turn_angle"),
                ("prop", "tunnel_width"),
                ("prop", "tunnel_height"),
                ("separator",),
                ("label", "Chambers and Rock"),
                ("prop", "chamber_count"),
                ("prop", "chamber_scale"),
                ("prop", "roughness"),
                ("separator",),
                ("operator", "mesh.cavecrafter_generate", "MESH_CUBE"),
            ],
        )

    def test_generation_side_effects_and_operator_result(self):
        scene = bpy.context.scene
        settings = scene.cavecrafter_settings
        settings.seed = 23
        settings.segments = 4
        settings.segment_length = 4.5
        settings.turn_angle = 20.0
        settings.chamber_count = 1
        settings.chamber_scale = 2.0
        settings.tunnel_width = 4.0
        settings.tunnel_height = 3.0
        settings.roughness = 0.4

        previous = bpy.data.objects.new("Previously Selected", None)
        scene.collection.objects.link(previous)
        previous.select_set(True)
        bpy.context.view_layer.objects.active = previous

        result = bpy.ops.mesh.cavecrafter_generate()
        self.assertEqual(result, {"FINISHED"})

        cave = bpy.data.objects.get("Cave System")
        collection = bpy.data.collections.get("Cave System")
        self.assertIsNotNone(cave)
        self.assertIsNotNone(collection)
        self.assertEqual(cave.type, "MESH")
        self.assertEqual(cave.data.name, "Cave System Mesh")
        self.assertIn(cave, collection.objects[:])
        self.assertIn(collection, scene.collection.children[:])
        self.assertTrue(cave["cavecrafter_generated"])
        self.assertEqual(cave["seed"], 23)
        self.assertFalse(previous.select_get())
        self.assertTrue(cave.select_get())
        self.assertEqual(bpy.context.view_layer.objects.active, cave)
        self.assertTrue(all(polygon.use_smooth for polygon in cave.data.polygons))

        material = bpy.data.materials.get("Cave Rock")
        self.assertIsNotNone(material)
        for actual, expected in zip(material.diffuse_color, (0.18, 0.16, 0.13, 1.0)):
            self.assertAlmostEqual(actual, expected)
        self.assertAlmostEqual(material.roughness, 0.92)
        self.assertEqual(cave.data.materials[0], material)
        shader = material.node_tree.nodes.get("Principled BSDF")
        if shader:
            self.assertEqual(
                tuple(shader.inputs["Base Color"].default_value),
                tuple(material.diffuse_color),
            )
            self.assertAlmostEqual(shader.inputs["Roughness"].default_value, 0.92)

    def test_operator_execute_reports_compatibility_message(self):
        class ReportCapture:
            def __init__(self):
                self.messages = []

            def report(self, levels, message):
                self.messages.append((set(levels), message))

        operator = ReportCapture()
        result = self.addon.CAVECRAFTER_OT_generate.execute(
            operator, bpy.context
        )

        self.assertEqual(result, {"FINISHED"})
        self.assertEqual(
            operator.messages,
            [({"INFO"}, "Cave system generated")],
        )

    def test_saved_blend_round_trip_preserves_settings_and_generated_data(self):
        scene = bpy.context.scene
        settings = scene.cavecrafter_settings
        expected = {
            "seed": 17,
            "segments": 7,
            "segment_length": 6.25,
            "turn_angle": 42.0,
            "tunnel_width": 5.5,
            "tunnel_height": 4.5,
            "chamber_count": 4,
            "chamber_scale": 3.1,
            "roughness": 0.73,
        }
        for name, value in expected.items():
            setattr(settings, name, value)
        self.assertEqual(bpy.ops.mesh.cavecrafter_generate(), {"FINISHED"})

        with tempfile.TemporaryDirectory() as temp_dir:
            blend_path = os.path.join(temp_dir, "compatibility-round-trip.blend")
            self.assertEqual(
                bpy.ops.wm.save_as_mainfile(filepath=blend_path), {"FINISHED"}
            )
            self.assertEqual(
                bpy.ops.wm.open_mainfile(filepath=blend_path), {"FINISHED"}
            )

            loaded_settings = bpy.context.scene.cavecrafter_settings
            for name, value in expected.items():
                actual = getattr(loaded_settings, name)
                if isinstance(value, float):
                    self.assertAlmostEqual(actual, value)
                else:
                    self.assertEqual(actual, value)
            self.assertTrue(hasattr(bpy.types.Scene, "cavecrafter_settings"))

            cave = bpy.data.objects.get("Cave System")
            self.assertIsNotNone(cave)
            self.assertEqual(cave.data.name, "Cave System Mesh")
            self.assertTrue(cave["cavecrafter_generated"])
            self.assertEqual(cave["seed"], expected["seed"])
            self.assertIn("Cave Rock", [material.name for material in cave.data.materials])
            self.assertIsNotNone(bpy.data.collections.get("Cave System"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
