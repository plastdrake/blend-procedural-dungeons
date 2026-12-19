"""Blender class and RNA registration for Cave Crafter."""

import bpy
from bpy.props import FloatProperty, PointerProperty

from .cave_guides import (
    CAVECRAFTER_OT_add_chamber_guide,
    CAVECRAFTER_OT_add_guide,
    CAVECRAFTER_PT_chamber_guide,
    _update_chamber_guide,
)
from .cave_operators import CAVECRAFTER_OT_generate
from .cave_panels import CAVECRAFTER_PT_panel
from .cave_properties import CAVECRAFTER_PG_settings


CLASSES = (
    CAVECRAFTER_PG_settings,
    CAVECRAFTER_OT_add_guide,
    CAVECRAFTER_OT_add_chamber_guide,
    CAVECRAFTER_OT_generate,
    CAVECRAFTER_PT_panel,
    CAVECRAFTER_PT_chamber_guide,
)


def register():
    bpy.types.Object.cavecrafter_width = FloatProperty(
        name="Width",
        description="Absolute room width in scene units",
        default=12.0,
        min=0.25,
        max=1000.0,
        subtype="DISTANCE",
        update=_update_chamber_guide,
    )
    bpy.types.Object.cavecrafter_length = FloatProperty(
        name="Length",
        description="Absolute room length in scene units",
        default=12.0,
        min=0.25,
        max=1000.0,
        subtype="DISTANCE",
        update=_update_chamber_guide,
    )
    bpy.types.Object.cavecrafter_height = FloatProperty(
        name="Height",
        description="Absolute room height in scene units",
        default=8.0,
        min=0.25,
        max=1000.0,
        subtype="DISTANCE",
        update=_update_chamber_guide,
    )
    bpy.types.Object.cavecrafter_rock_noise_scale = FloatProperty(
        name="Rock Noise Scale",
        description=(
            "World-space size of this room's rock features; increase for "
            "broader rocks in larger rooms"
        ),
        default=1.0,
        min=0.1,
        max=100.0,
    )
    bpy.types.Object.cavecrafter_shape_distortion = FloatProperty(
        name="Shape Distortion",
        description=(
            "Increase visible room-surface irregularity without changing "
            "the room outline or dimensions"
        ),
        default=0.4,
        min=0.0,
        max=1.0,
    )
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.cavecrafter_settings = PointerProperty(
        type=CAVECRAFTER_PG_settings
    )


def unregister():
    del bpy.types.Scene.cavecrafter_settings
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
    del bpy.types.Object.cavecrafter_width
    del bpy.types.Object.cavecrafter_length
    del bpy.types.Object.cavecrafter_height
    del bpy.types.Object.cavecrafter_rock_noise_scale
    del bpy.types.Object.cavecrafter_shape_distortion
