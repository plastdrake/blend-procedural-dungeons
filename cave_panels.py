"""Cave Crafter sidebar panels."""

import bpy

from .cave_guides import (
    CAVECRAFTER_OT_add_chamber_guide,
    CAVECRAFTER_OT_add_guide,
    CAVECRAFTER_PT_chamber_guide,
)
from .cave_operators import CAVECRAFTER_OT_generate


class CAVECRAFTER_PT_panel(bpy.types.Panel):
    bl_label = "Cave Crafter"
    bl_idname = "CAVECRAFTER_PT_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Cave Crafter"

    def draw(self, context):
        layout = self.layout
        settings = context.scene.cavecrafter_settings

        layout.prop(settings, "generation_mode")
        layout.prop(settings, "seed")
        if settings.generation_mode == "GUIDES":
            layout.label(text="Edit Path Guides in the Viewport")
            row = layout.row(align=True)
            main = row.operator(
                CAVECRAFTER_OT_add_guide.bl_idname,
                text="Main Path",
                icon="CURVE_PATH",
            )
            main.guide_kind = "main"
            branch = row.operator(
                CAVECRAFTER_OT_add_guide.bl_idname,
                text="Side Passage",
                icon="CURVE_BEZCURVE",
            )
            branch.guide_kind = "branch"
            loop = layout.operator(
                CAVECRAFTER_OT_add_guide.bl_idname,
                text="Loop",
                icon="CURVE_NCURVE",
            )
            loop.guide_kind = "loop"
            layout.operator(
                CAVECRAFTER_OT_add_chamber_guide.bl_idname,
                text="Chamber Volume",
                icon="SPHERE",
            )
            layout.label(
                text="Place the 3D cursor at a junction before adding a branch."
            )
            layout.prop(settings, "tunnel_width")
            layout.prop(settings, "tunnel_height")
            layout.prop(settings, "max_slope")
        else:
            layout.separator()
            layout.label(text="Passage")
            layout.prop(settings, "segments")
            layout.prop(settings, "segment_length")
            layout.prop(settings, "turn_angle")
            layout.prop(settings, "tunnel_width")
            layout.prop(settings, "tunnel_height")
            layout.separator()
            layout.label(text="Connections")
            layout.prop(settings, "side_passage_count")
            layout.prop(settings, "branch_length")
            layout.prop(settings, "loop_count")
            layout.prop(settings, "closed_main_loop")
            layout.separator()
            layout.label(text="Chambers")
            layout.prop(settings, "chamber_count")
            layout.prop(settings, "chamber_width_min")
            layout.prop(settings, "chamber_width_max")
            layout.prop(settings, "chamber_height_min")
            layout.prop(settings, "chamber_height_max")
            layout.prop(settings, "chamber_length")
            layout.separator()
            layout.label(text="Elevation")
            layout.prop(settings, "vertical_relief")
            layout.prop(settings, "max_slope")
        layout.separator()
        layout.prop(settings, "merge_resolution")
        layout.separator()
        layout.label(text="Rock")
        layout.prop(settings, "roughness")
        layout.prop(settings, "rock_noise_scale")
        layout.prop(settings, "rock_sharpness")
        layout.prop(settings, "rock_surface_smoothing")
        layout.prop(settings, "corridor_distortion")
        layout.prop(settings, "corridor_distortion_scale")
        layout.prop(settings, "floor_roughness")
        layout.separator()
        layout.operator(CAVECRAFTER_OT_generate.bl_idname, icon="MESH_CUBE")
