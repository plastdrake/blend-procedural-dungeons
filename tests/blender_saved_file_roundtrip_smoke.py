"""Blender 5.2 saved-file compatibility checks for Cave Crafter.

Run from the repository root with:
    blender --background --factory-startup --python tests/blender_saved_file_roundtrip_smoke.py
"""

import importlib
import math
import sys
import tempfile
from pathlib import Path

import bpy


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT.parent))
addon = importlib.import_module(PROJECT_ROOT.name)
guide_module = importlib.import_module(PROJECT_ROOT.name + ".cave_guides")


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def require_close(actual, expected, message, tolerance=1e-5):
    require(
        math.isclose(actual, expected, rel_tol=0.0, abs_tol=tolerance),
        "{}: expected {!r}, got {!r}".format(message, expected, actual),
    )


require(
    bpy.app.version[:2] == (5, 2),
    "This saved-file validation is specified for Blender 5.2.",
)

bpy.ops.wm.read_factory_settings(use_empty=True)
addon.register()
try:
    settings = bpy.context.scene.cavecrafter_settings
    settings.generation_mode = "RANDOM"
    settings.seed = 41
    settings.segments = 3
    settings.segment_length = 2.25
    settings.turn_angle = 0.0
    settings.tunnel_width = 5.5
    settings.tunnel_height = 3.25
    settings.chamber_count = 0
    settings.side_passage_count = 0
    settings.loop_count = 0
    settings.merge_resolution = 0.75
    settings.roughness = 0.23
    settings.rock_noise_scale = 1.4
    settings.rock_sharpness = 1.6
    settings.corridor_distortion = 0.15
    settings.corridor_distortion_scale = 3.5
    settings.floor_roughness = 0.42

    require(
        bpy.ops.mesh.cavecrafter_generate() == {"FINISHED"},
        "Procedural cave generation failed before saving.",
    )
    cave = bpy.context.view_layer.objects.active
    require(
        cave is not None
        and cave.name == "Cave System"
        and cave.data.name == "Cave System Mesh",
        "Generated cave object identity changed.",
    )
    require(
        bpy.ops.mesh.cavecrafter_add_guide(guide_kind="main") == {"FINISHED"},
        "Main guide creation failed before saving.",
    )
    require(
        bpy.ops.mesh.cavecrafter_add_chamber_guide() == {"FINISHED"},
        "Chamber guide creation failed before saving.",
    )
    chamber = bpy.context.view_layer.objects.active
    chamber.cavecrafter_width = 15.25
    chamber.cavecrafter_length = 10.5
    chamber.cavecrafter_height = 6.75
    chamber.cavecrafter_rock_noise_scale = 1.35
    chamber.cavecrafter_shape_distortion = 0.27
    chamber.cavecrafter_shape_distortion_scale = 6.25

    cave_vertices = tuple(tuple(vertex.co) for vertex in cave.data.vertices)
    cave_faces = tuple(
        tuple(polygon.vertices) for polygon in cave.data.polygons
    )
    cave_materials = tuple(
        material.name if material is not None else None
        for material in cave.data.materials
    )
    expected_settings = {
        "generation_mode": "RANDOM",
        "seed": 41,
        "segments": 3,
        "segment_length": 2.25,
        "turn_angle": 0.0,
        "tunnel_width": 5.5,
        "tunnel_height": 3.25,
        "chamber_count": 0,
        "side_passage_count": 0,
        "loop_count": 0,
        "merge_resolution": 0.75,
        "roughness": 0.23,
        "rock_noise_scale": 1.4,
        "rock_sharpness": 1.6,
        "corridor_distortion": 0.15,
        "corridor_distortion_scale": 3.5,
        "floor_roughness": 0.42,
    }

    with tempfile.TemporaryDirectory(prefix="cave-crafter-blend-") as temp_dir:
        blend_path = str(Path(temp_dir) / "feature_roundtrip.blend")
        require(
            bpy.ops.wm.save_as_mainfile(filepath=blend_path) == {"FINISHED"},
            "Saving the generated feature scene failed.",
        )
        require(
            bpy.ops.wm.open_mainfile(filepath=blend_path) == {"FINISHED"},
            "Reopening the saved feature scene failed.",
        )

        reopened_settings = bpy.context.scene.cavecrafter_settings
        for name, expected in expected_settings.items():
            actual = getattr(reopened_settings, name)
            if isinstance(expected, float):
                require_close(actual, expected, "Saved setting {!r}".format(name))
            else:
                require(
                    actual == expected,
                    "Saved setting {!r} changed: expected {!r}, got {!r}".format(
                        name, expected, actual
                    ),
                )

        reopened_cave = bpy.data.objects.get("Cave System")
        require(reopened_cave is not None, "Saved generated cave object is missing.")
        require(
            reopened_cave.data.name == "Cave System Mesh",
            "Saved generated mesh datablock name changed.",
        )
        require(
            reopened_cave.get("cavecrafter_generated") is True
            and reopened_cave.get("seed") == 41
            and reopened_cave.get("side_passage_count") == 0
            and reopened_cave.get("loop_count") == 0
            and reopened_cave.get("closed_main_loop") is False,
            "Generated object metadata did not survive the saved-file round-trip.",
        )
        require(
            len(reopened_cave.data.vertices) == len(cave_vertices)
            and len(reopened_cave.data.polygons) == len(cave_faces),
            "Generated mesh topology counts changed after reopening.",
        )
        require(
            tuple(tuple(polygon.vertices) for polygon in reopened_cave.data.polygons)
            == cave_faces,
            "Generated mesh polygon indices changed after reopening.",
        )
        for vertex_index, expected_co in enumerate(cave_vertices):
            for axis, expected_value in enumerate(expected_co):
                require_close(
                    reopened_cave.data.vertices[vertex_index].co[axis],
                    expected_value,
                    "Saved mesh vertex {} axis {}".format(vertex_index, axis),
                )
        require(
            tuple(
                material.name if material is not None else None
                for material in reopened_cave.data.materials
            )
            == cave_materials
            and "Cave Rock" in cave_materials,
            "Generated mesh material assignments changed after reopening.",
        )

        reopened_guide = bpy.data.objects.get("Cave Main Guide")
        require(reopened_guide is not None, "Saved main guide object is missing.")
        require(
            reopened_guide.get("cavecrafter_guide_kind") == "main",
            "Saved main guide metadata changed.",
        )
        reopened_chamber = bpy.data.objects.get("Cave Chamber Volume")
        require(reopened_chamber is not None, "Saved chamber guide is missing.")
        require(
            reopened_chamber.get("cavecrafter_guide_kind") == "chamber",
            "Saved chamber guide metadata changed.",
        )
        for name, expected in (
            ("cavecrafter_width", 15.25),
            ("cavecrafter_length", 10.5),
            ("cavecrafter_height", 6.75),
            ("cavecrafter_rock_noise_scale", 1.35),
            ("cavecrafter_shape_distortion", 0.27),
            ("cavecrafter_shape_distortion_scale", 6.25),
        ):
            require_close(
                getattr(reopened_chamber, name),
                expected,
                "Saved chamber property {!r}".format(name),
            )

        guide_collection = bpy.data.collections.get(guide_module.GUIDE_COLLECTION_NAME)
        require(
            guide_collection is not None
            and reopened_guide.name in guide_collection.objects
            and reopened_chamber.name in guide_collection.objects
            and guide_collection in bpy.context.scene.collection.children[:],
            "Guide collection/object links did not survive reopening.",
        )
finally:
    addon.unregister()

require(
    not hasattr(bpy.types.Scene, "cavecrafter_settings"),
    "Unregistration left the scene settings property registered.",
)
print("SAVED_FILE_ROUNDTRIP_PASS")
