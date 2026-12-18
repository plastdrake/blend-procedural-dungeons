"""Cave Crafter Blender extension."""

import bpy
from bpy.props import FloatProperty, IntProperty, PointerProperty

from .cave_geometry import build_cave_mesh, generate_stations


class CAVECRAFTER_PG_settings(bpy.types.PropertyGroup):
    seed: IntProperty(
        name="Seed",
        description="Repeatable random seed for the cave layout",
        default=1,
        min=0,
    )
    segments: IntProperty(
        name="Segments",
        description="Number of route sections",
        default=12,
        min=3,
        max=64,
    )
    segment_length: FloatProperty(
        name="Segment Length",
        description="Average distance between route points",
        default=5.0,
        min=1.0,
        max=20.0,
        subtype="DISTANCE",
    )
    turn_angle: FloatProperty(
        name="Turn Angle",
        description="Maximum random turn between route sections",
        default=35.0,
        min=0.0,
        max=90.0,
    )
    tunnel_width: FloatProperty(
        name="Tunnel Width",
        description="Walkable passage width",
        default=4.0,
        min=1.5,
        max=12.0,
        subtype="DISTANCE",
    )
    tunnel_height: FloatProperty(
        name="Tunnel Height",
        description="Height from the floor to the cave ceiling",
        default=3.0,
        min=1.5,
        max=10.0,
        subtype="DISTANCE",
    )
    chamber_count: IntProperty(
        name="Chambers",
        description="Number of widened sections along the route",
        default=3,
        min=0,
        max=20,
    )
    chamber_scale: FloatProperty(
        name="Chamber Scale",
        description="Width and height multiplier for chamber sections",
        default=2.2,
        min=1.2,
        max=4.0,
    )
    roughness: FloatProperty(
        name="Rockiness",
        description="Amount of rocky variation in the walls and ceiling",
        default=0.45,
        min=0.0,
        max=1.0,
    )


class CAVECRAFTER_OT_generate(bpy.types.Operator):
    bl_idname = "mesh.cavecrafter_generate"
    bl_label = "Generate Cave System"
    bl_description = "Create a winding cave passage with wider chambers"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        settings = context.scene.cavecrafter_settings
        stations = generate_stations(
            segments=settings.segments,
            segment_length=settings.segment_length,
            seed=settings.seed,
            turn_angle_degrees=settings.turn_angle,
            chamber_count=settings.chamber_count,
            chamber_scale=settings.chamber_scale,
        )
        vertices, faces = build_cave_mesh(
            stations=stations,
            tunnel_width=settings.tunnel_width,
            tunnel_height=settings.tunnel_height,
            roughness=settings.roughness,
            seed=settings.seed,
        )

        mesh = bpy.data.meshes.new("Cave System Mesh")
        mesh.from_pydata(vertices, [], faces)
        mesh.update()
        for polygon in mesh.polygons:
            polygon.use_smooth = True

        material = bpy.data.materials.new("Cave Rock")
        material.diffuse_color = (0.18, 0.16, 0.13, 1.0)
        material.roughness = 0.92
        if material.use_nodes:
            shader = material.node_tree.nodes.get("Principled BSDF")
            if shader:
                shader.inputs["Base Color"].default_value = material.diffuse_color
                shader.inputs["Roughness"].default_value = material.roughness
        mesh.materials.append(material)

        collection = bpy.data.collections.new("Cave System")
        context.scene.collection.children.link(collection)
        cave_object = bpy.data.objects.new("Cave System", mesh)
        collection.objects.link(cave_object)
        cave_object["cavecrafter_generated"] = True
        cave_object["seed"] = settings.seed

        for selected_object in context.selected_objects:
            selected_object.select_set(False)
        cave_object.select_set(True)
        context.view_layer.objects.active = cave_object

        self.report({"INFO"}, "Cave system generated")
        return {"FINISHED"}


class CAVECRAFTER_PT_panel(bpy.types.Panel):
    bl_label = "Cave Crafter"
    bl_idname = "CAVECRAFTER_PT_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Cave Crafter"

    def draw(self, context):
        layout = self.layout
        settings = context.scene.cavecrafter_settings

        layout.prop(settings, "seed")
        layout.separator()
        layout.label(text="Passage")
        layout.prop(settings, "segments")
        layout.prop(settings, "segment_length")
        layout.prop(settings, "turn_angle")
        layout.prop(settings, "tunnel_width")
        layout.prop(settings, "tunnel_height")
        layout.separator()
        layout.label(text="Chambers and Rock")
        layout.prop(settings, "chamber_count")
        layout.prop(settings, "chamber_scale")
        layout.prop(settings, "roughness")
        layout.separator()
        layout.operator(CAVECRAFTER_OT_generate.bl_idname, icon="MESH_CUBE")


CLASSES = (
    CAVECRAFTER_PG_settings,
    CAVECRAFTER_OT_generate,
    CAVECRAFTER_PT_panel,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.cavecrafter_settings = PointerProperty(
        type=CAVECRAFTER_PG_settings
    )


def unregister():
    del bpy.types.Scene.cavecrafter_settings
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
