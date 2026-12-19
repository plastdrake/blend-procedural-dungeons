"""Blender 5.2 checks for the extracted Cave Crafter add-on modules.

Run from the repository root with:
    blender --background --factory-startup --python tests/blender_addon_modules_smoke.py
"""

import importlib
import sys
from pathlib import Path
from types import SimpleNamespace

import bpy


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT.parent))
addon = importlib.import_module(PROJECT_ROOT.name)
properties_module = importlib.import_module(PROJECT_ROOT.name + ".cave_properties")
operators_module = importlib.import_module(PROJECT_ROOT.name + ".cave_operators")
panels_module = importlib.import_module(PROJECT_ROOT.name + ".cave_panels")
registration_module = importlib.import_module(
    PROJECT_ROOT.name + ".cave_registration"
)


def require(condition, message):
    if not condition:
        raise AssertionError(message)


class RecordingLayout:
    def __init__(self):
        self.properties = []
        self.labels = []
        self.operators = []
        self.separators = 0

    def prop(self, settings, name):
        self.properties.append(name)

    def label(self, text):
        self.labels.append(text)

    def operator(self, operator_id, **kwargs):
        operator = SimpleNamespace()
        self.operators.append((operator_id, kwargs, operator))
        return operator

    def row(self, **kwargs):
        return self

    def separator(self):
        self.separators += 1


require(
    addon.CAVECRAFTER_PG_settings is properties_module.CAVECRAFTER_PG_settings,
    "The package entry point must re-export the property group.",
)
require(
    addon.CAVECRAFTER_OT_generate is operators_module.CAVECRAFTER_OT_generate,
    "The package entry point must re-export the generation operator.",
)
require(
    addon.CAVECRAFTER_PT_panel is panels_module.CAVECRAFTER_PT_panel,
    "The package entry point must re-export the main panel.",
)
require(
    addon.CLASSES is registration_module.CLASSES,
    "The package entry point must re-export the registration class tuple.",
)
require(
    addon.register is registration_module.register
    and addon.unregister is registration_module.unregister,
    "The package entry point must re-export registration lifecycle functions.",
)
require(
    addon._reopen_cave_entrances is operators_module._reopen_cave_entrances,
    "The package entry point must retain the mesh helper import path.",
)

require(
    addon.CAVECRAFTER_OT_generate.bl_idname == "mesh.cavecrafter_generate",
    "Generation operator identifier changed.",
)
require(
    addon.CAVECRAFTER_OT_generate.bl_label == "Generate Cave System",
    "Generation operator label changed.",
)
require(
    addon.CAVECRAFTER_OT_generate.bl_description
    == "Create a winding cave passage with wider chambers",
    "Generation operator description changed.",
)
require(
    addon.CAVECRAFTER_OT_generate.bl_options == {"REGISTER", "UNDO"},
    "Generation operator options changed.",
)
require(
    addon.CAVECRAFTER_PT_panel.bl_idname == "CAVECRAFTER_PT_panel"
    and addon.CAVECRAFTER_PT_panel.bl_label == "Cave Crafter",
    "Main panel identity or label changed.",
)
require(
    addon.CAVECRAFTER_PT_chamber_guide.bl_parent_id
    == addon.CAVECRAFTER_PT_panel.bl_idname,
    "The chamber-guide panel parent relationship changed.",
)

random_layout = RecordingLayout()
addon.CAVECRAFTER_PT_panel.draw(
    SimpleNamespace(layout=random_layout),
    SimpleNamespace(
        scene=SimpleNamespace(
            cavecrafter_settings=SimpleNamespace(generation_mode="RANDOM")
        )
    ),
)
require(
    random_layout.properties
    == [
        "generation_mode",
        "seed",
        "segments",
        "segment_length",
        "turn_angle",
        "tunnel_width",
        "tunnel_height",
        "side_passage_count",
        "branch_length",
        "loop_count",
        "closed_main_loop",
        "chamber_count",
        "chamber_width_min",
        "chamber_width_max",
        "chamber_height_min",
        "chamber_height_max",
        "chamber_length",
        "vertical_relief",
        "max_slope",
        "merge_resolution",
        "roughness",
        "rock_noise_scale",
        "rock_sharpness",
        "corridor_distortion",
        "corridor_distortion_scale",
        "floor_roughness",
    ],
    "Procedural panel controls or draw order changed.",
)
require(
    random_layout.operators[-1][0] == "mesh.cavecrafter_generate",
    "Procedural panel lost its generation action.",
)

guided_layout = RecordingLayout()
addon.CAVECRAFTER_PT_panel.draw(
    SimpleNamespace(layout=guided_layout),
    SimpleNamespace(
        scene=SimpleNamespace(
            cavecrafter_settings=SimpleNamespace(generation_mode="GUIDES")
        )
    ),
)
require(
    guided_layout.properties
    == [
        "generation_mode",
        "seed",
        "tunnel_width",
        "tunnel_height",
        "max_slope",
        "merge_resolution",
        "roughness",
        "rock_noise_scale",
        "rock_sharpness",
        "corridor_distortion",
        "corridor_distortion_scale",
        "floor_roughness",
    ],
    "Guide-based panel controls or draw order changed.",
)
require(
    [item[0] for item in guided_layout.operators]
    == [
        "mesh.cavecrafter_add_guide",
        "mesh.cavecrafter_add_guide",
        "mesh.cavecrafter_add_guide",
        "mesh.cavecrafter_add_chamber_guide",
        "mesh.cavecrafter_generate",
    ],
    "Guide-based panel lost a guide or generation action.",
)
require(
    [item[2].guide_kind for item in guided_layout.operators[:3]]
    == ["main", "branch", "loop"],
    "Guide buttons no longer configure the required guide kinds.",
)

chamber_layout = RecordingLayout()
addon.CAVECRAFTER_PT_chamber_guide.draw(
    SimpleNamespace(layout=chamber_layout),
    SimpleNamespace(
        object=SimpleNamespace(
            type="MESH",
            cavecrafter_width=12.0,
            cavecrafter_length=12.0,
            cavecrafter_height=8.0,
            cavecrafter_rock_noise_scale=1.0,
            cavecrafter_shape_distortion=0.4,
            cavecrafter_shape_distortion_scale=4.0,
        )
    ),
)
require(
    chamber_layout.properties
    == [
        "cavecrafter_width",
        "cavecrafter_length",
        "cavecrafter_height",
        "cavecrafter_rock_noise_scale",
        "cavecrafter_shape_distortion",
        "cavecrafter_shape_distortion_scale",
    ],
    "Chamber panel controls or draw order changed.",
)

bpy.ops.wm.read_factory_settings(use_empty=True)
addon.register()
try:
    expected_classes = (
        addon.CAVECRAFTER_PG_settings,
        addon.CAVECRAFTER_OT_add_guide,
        addon.CAVECRAFTER_OT_add_chamber_guide,
        addon.CAVECRAFTER_OT_generate,
        addon.CAVECRAFTER_PT_panel,
        addon.CAVECRAFTER_PT_chamber_guide,
    )
    require(addon.CLASSES == expected_classes, "Registration class order changed.")

    settings = bpy.context.scene.cavecrafter_settings
    properties = addon.CAVECRAFTER_PG_settings.bl_rna.properties
    expected_property_names = (
        "generation_mode",
        "seed",
        "segments",
        "segment_length",
        "turn_angle",
        "tunnel_width",
        "tunnel_height",
        "chamber_count",
        "chamber_scale",
        "chamber_width_min",
        "chamber_width_max",
        "chamber_height_min",
        "chamber_height_max",
        "chamber_length",
        "side_passage_count",
        "branch_length",
        "loop_count",
        "closed_main_loop",
        "vertical_relief",
        "max_slope",
        "roughness",
        "rock_noise_scale",
        "corridor_distortion",
        "corridor_distortion_scale",
        "merge_resolution",
        "floor_roughness",
    )
    require(
        all(name in properties for name in expected_property_names),
        "At least one saved generation property is missing from RNA.",
    )
    require(
        properties["generation_mode"].default == "RANDOM"
        and tuple(
            item.identifier
            for item in properties["generation_mode"].enum_items
        )
        == ("RANDOM", "GUIDES"),
        "Generation-mode enum/default changed.",
    )
    require(
        properties["seed"].default == 1
        and properties["seed"].hard_min == 0
        and properties["segments"].default == 12
        and properties["segments"].hard_min == 3
        and properties["segments"].hard_max == 256,
        "Core integer property defaults or ranges changed.",
    )
    require(
        properties["tunnel_width"].default == 4.0
        and properties["tunnel_width"].hard_min == 0.25
        and properties["tunnel_width"].hard_max == 100.0
        and properties["tunnel_width"].description
        == "Passage width; very small values may be impassable",
        "Tunnel-width property contract changed.",
    )
    require(
        properties["rock_noise_scale"].hard_max == 100.0
        and properties["rock_sharpness"].hard_min == 0.25
        and properties["rock_sharpness"].hard_max == 4.0
        and abs(properties["merge_resolution"].hard_min - 0.05) < 1e-5
        and properties["merge_resolution"].hard_max == 2.0,
        "Expanded rock or mesh-resolution ranges changed.",
    )
    require(
        "cavecrafter_settings" in bpy.types.Scene.bl_rna.properties
        and all(
            name in bpy.types.Object.bl_rna.properties
            for name in (
                "cavecrafter_width",
                "cavecrafter_length",
                "cavecrafter_height",
                "cavecrafter_rock_noise_scale",
                "cavecrafter_shape_distortion",
                "cavecrafter_shape_distortion_scale",
            )
        ),
        "Scene or chamber-guide RNA properties were not registered.",
    )
    require(
        bpy.types.Object.bl_rna.properties["cavecrafter_width"].hard_max
        == 1000.0
        and bpy.types.Object.bl_rna.properties[
            "cavecrafter_rock_noise_scale"
        ].hard_max
        == 100.0,
        "Expanded chamber-guide ranges changed.",
    )

    settings.generation_mode = "RANDOM"
    settings.seed = 23
    settings.segments = 3
    settings.segment_length = 2.0
    settings.turn_angle = 0.0
    settings.chamber_count = 0
    settings.side_passage_count = 0
    settings.loop_count = 0
    settings.merge_resolution = 2.0
    result = bpy.ops.mesh.cavecrafter_generate()
    require(result == {"FINISHED"}, "Procedural generation operator failed.")
    cave_object = bpy.context.view_layer.objects.active
    require(
        cave_object is not None
        and cave_object.name == "Cave System"
        and cave_object.data.name == "Cave System Mesh",
        "Generated cave object or mesh name changed.",
    )
    require(
        cave_object.get("cavecrafter_generated") is True
        and cave_object.get("seed") == 23
        and cave_object.get("side_passage_count") == 0
        and cave_object.get("loop_count") == 0
        and cave_object.get("closed_main_loop") is False,
        "Generated cave object metadata changed.",
    )
    require(
        len(cave_object.data.vertices) > 0
        and len(cave_object.data.polygons) > 0
        and cave_object.data.materials[0].name == "Cave Rock"
        and cave_object.select_get(),
        "Generated mesh, material, or selection contract changed.",
    )

    require(
        bpy.ops.mesh.cavecrafter_add_guide(guide_kind="main") == {"FINISHED"},
        "Main guide creation failed after module extraction.",
    )
    settings.generation_mode = "GUIDES"
    result = bpy.ops.mesh.cavecrafter_generate()
    require(result == {"FINISHED"}, "Guide-based generation operator failed.")
    guided_object = bpy.context.view_layer.objects.active
    require(
        guided_object is not cave_object
        and guided_object.get("cavecrafter_generated") is True
        and len(guided_object.data.vertices) > 0
        and len(guided_object.data.polygons) > 0,
        "Guide-based generated cave data or active selection changed.",
    )
finally:
    addon.unregister()

require(
    not hasattr(bpy.types.Scene, "cavecrafter_settings"),
    "Unregistration left the scene settings property registered.",
)
require(
    not hasattr(bpy.types.Object, "cavecrafter_width")
    and not hasattr(bpy.types.Object, "cavecrafter_length")
    and not hasattr(bpy.types.Object, "cavecrafter_height")
    and not hasattr(bpy.types.Object, "cavecrafter_rock_noise_scale")
    and not hasattr(bpy.types.Object, "cavecrafter_shape_distortion")
    and not hasattr(bpy.types.Object, "cavecrafter_shape_distortion_scale"),
    "Unregistration left chamber-guide properties registered.",
)
print("ADDON_MODULES_SMOKE_PASS")
