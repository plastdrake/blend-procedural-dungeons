"""Blender 5.2 guide-workflow smoke checks.

Run from the repository root with:
    blender --background --factory-startup --python tests/blender_guide_workflow_smoke.py
"""

import importlib
import sys
from pathlib import Path

import bpy


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT.parent))
addon = importlib.import_module(PROJECT_ROOT.name)
guide_module = importlib.import_module(PROJECT_ROOT.name + ".cave_guides")


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def expect_cancelled(operator_call, report_text):
    try:
        result = operator_call()
    except RuntimeError as error:
        require(report_text in str(error), "Operator cancellation report changed.")
        return {"CANCELLED"}
    return result


require(
    addon._read_cave_guides is guide_module._read_cave_guides,
    "The add-on entry point must re-export the guide reader.",
)
require(
    addon.CAVECRAFTER_OT_add_guide is guide_module.CAVECRAFTER_OT_add_guide,
    "The add-on entry point must re-export the guide operator.",
)
require(
    addon.CAVECRAFTER_PT_chamber_guide
    is guide_module.CAVECRAFTER_PT_chamber_guide,
    "The add-on entry point must re-export the chamber guide panel.",
)

bpy.ops.wm.read_factory_settings(use_empty=True)
addon.register()
try:
    scene = bpy.context.scene
    require(
        expect_cancelled(
            lambda: bpy.ops.mesh.cavecrafter_add_guide(guide_kind="branch"),
            "Create a Main Path guide first.",
        ) == {"CANCELLED"},
        "A branch without a main guide must be rejected.",
    )
    require(
        bpy.ops.mesh.cavecrafter_add_guide(guide_kind="main") == {"FINISHED"},
        "Creating a main guide must succeed.",
    )
    main_guide = bpy.context.object
    require(main_guide.name == "Cave Main Guide", "Main guide name changed.")
    require(
        main_guide.get("cavecrafter_guide_kind") == "main",
        "Main guide kind property changed.",
    )
    require(
        expect_cancelled(
            lambda: bpy.ops.mesh.cavecrafter_add_guide(guide_kind="main"),
            "A Main Path guide already exists.",
        ) == {"CANCELLED"},
        "A second main guide must be rejected.",
    )
    require(
        bpy.ops.mesh.cavecrafter_add_guide(guide_kind="branch") == {"FINISHED"},
        "Creating a branch guide must succeed.",
    )
    require(
        bpy.ops.mesh.cavecrafter_add_guide(guide_kind="loop") == {"FINISHED"},
        "Creating a loop guide must succeed.",
    )
    require(
        bpy.ops.mesh.cavecrafter_add_chamber_guide() == {"FINISHED"},
        "Creating a chamber guide must succeed.",
    )

    chamber = bpy.context.object
    require(chamber.name == "Cave Chamber Volume", "Chamber guide name changed.")
    require(
        bpy.context.view_layer.objects.active is chamber and chamber.select_get(),
        "Chamber guide active/selection behavior changed.",
    )
    require(
        not main_guide.select_get(),
        "Creating a new guide did not deselect the previous guide.",
    )
    require(
        chamber.get("cavecrafter_guide_kind") == "chamber",
        "Chamber guide kind property changed.",
    )
    require(
        chamber.name in bpy.data.collections[guide_module.GUIDE_COLLECTION_NAME].objects,
        "Chamber guide is not linked to the guide collection.",
    )
    require(
        tuple(round(value, 5) for value in (chamber.cavecrafter_width,
                                            chamber.cavecrafter_length,
                                            chamber.cavecrafter_height))
        == (12.0, 12.0, 8.0),
        "Chamber guide default dimensions changed.",
    )
    bounds = [
        tuple(vertex.co)
        for vertex in chamber.data.vertices
    ]
    for axis, half_extent in enumerate((6.0, 6.0, 4.0)):
        require(
            abs(min(point[axis] for point in bounds) + half_extent) <= 1e-5
            and abs(max(point[axis] for point in bounds) - half_extent) <= 1e-5,
            "Chamber dimension update did not resize its bound mesh.",
        )

    points, is_closed = addon._world_curve_points(main_guide)
    require(len(points) >= 3 and not is_closed, "Main curve sampling changed.")
    (
        parsed_main_points,
        parsed_closed,
        secondary_guides,
        chamber_guides,
        room_guides,
    ) = addon._read_cave_guides(scene)
    require(len(parsed_main_points) == len(points), "Main guide interpretation changed.")
    require(parsed_closed is False, "Main guide closed state changed.")
    require(
        {kind for kind, _ in secondary_guides} == {"branch", "loop"},
        "Branch or loop guide interpretation is missing.",
    )
    require(len(chamber_guides) == 1, "Chamber guide interpretation is missing.")
    require(
        len(room_guides) == 1
        and tuple(room_guides[0][1:4]) == (12.0, 12.0, 8.0),
        "Chamber dimensions were not interpreted correctly.",
    )
    require(
        bpy.data.collections[guide_module.GUIDE_COLLECTION_NAME]
        in scene.collection.children[:],
        "Guide collection is not linked to the active scene.",
    )
finally:
    addon.unregister()

require(
    not hasattr(bpy.types.Scene, "cavecrafter_settings"),
    "Unregistration left the scene settings property registered.",
)
print("GUIDE_WORKFLOW_SMOKE_PASS")
