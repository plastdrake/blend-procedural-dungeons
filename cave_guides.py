"""Blender guide creation and interpretation workflows for Cave Crafter."""

import bpy
from bpy.props import EnumProperty
from mathutils import Quaternion, Vector


GUIDE_COLLECTION_NAME = "Cave Guides"


def _update_chamber_guide(obj, _context):
    if obj.type != "MESH":
        return
    if obj.data.users > 1:
        obj.data = obj.data.copy()
    half_dimensions = (
        obj.cavecrafter_width * 0.5,
        obj.cavecrafter_length * 0.5,
        obj.cavecrafter_height * 0.5,
    )
    for vertex in obj.data.vertices:
        vertex.co.x = (
            half_dimensions[0] if vertex.co.x >= 0.0 else -half_dimensions[0]
        )
        vertex.co.y = (
            half_dimensions[1] if vertex.co.y >= 0.0 else -half_dimensions[1]
        )
        vertex.co.z = (
            half_dimensions[2] if vertex.co.z >= 0.0 else -half_dimensions[2]
        )
    obj.data.update()


def _guide_collection(scene):
    collection = bpy.data.collections.get(GUIDE_COLLECTION_NAME)
    if collection is None:
        collection = bpy.data.collections.new(GUIDE_COLLECTION_NAME)
    if collection.name not in scene.collection.children:
        scene.collection.children.link(collection)
    return collection


def _world_curve_points(obj):
    if obj.type != "CURVE" or len(obj.data.splines) != 1:
        raise ValueError(
            f"Guide '{obj.name}' must be a Curve with exactly one spline."
        )

    spline = obj.data.splines[0]
    points = []
    if spline.type == "BEZIER":
        bezier_points = spline.bezier_points
        if len(bezier_points) < 2:
            raise ValueError(f"Guide '{obj.name}' needs at least two points.")
        segment_count = (
            len(bezier_points) if spline.use_cyclic_u else len(bezier_points) - 1
        )
        resolution = max(2, obj.data.resolution_u)
        for segment_index in range(segment_count):
            first = bezier_points[segment_index]
            second = bezier_points[(segment_index + 1) % len(bezier_points)]
            for sample_index in range(resolution):
                t = sample_index / resolution
                inverse_t = 1.0 - t
                local_point = (
                    first.co * (inverse_t ** 3)
                    + first.handle_right * (3.0 * inverse_t ** 2 * t)
                    + second.handle_left * (3.0 * inverse_t * t ** 2)
                    + second.co * (t ** 3)
                )
                world_point = obj.matrix_world @ local_point
                points.append(tuple(world_point))
        if not spline.use_cyclic_u:
            points.append(tuple(obj.matrix_world @ bezier_points[-1].co))
    elif spline.type == "POLY":
        points = [
            tuple(obj.matrix_world @ Vector(point.co[:3]))
            for point in spline.points
        ]
    else:
        raise ValueError(
            f"Guide '{obj.name}' must use a Bezier or Poly spline."
        )

    return points, spline.use_cyclic_u


def _read_cave_guides(scene):
    guide_objects = [
        obj for obj in scene.objects if obj.get("cavecrafter_guide_kind")
    ]
    main_guides = [
        obj
        for obj in guide_objects
        if obj["cavecrafter_guide_kind"] == "main"
    ]
    if len(main_guides) != 1:
        raise ValueError(
            "Guide mode needs exactly one Main Path guide in the scene."
        )

    main_points, main_is_closed = _world_curve_points(main_guides[0])
    secondary_guides = []
    chamber_guides = []
    room_guides = []
    for guide in guide_objects:
        guide_kind = guide["cavecrafter_guide_kind"]
        if guide_kind in {"branch", "loop"}:
            points, _ = _world_curve_points(guide)
            secondary_guides.append((guide_kind, points))
        elif guide_kind == "chamber":
            world_scale = guide.matrix_world.to_scale()
            if guide.type == "MESH" and hasattr(guide, "cavecrafter_width"):
                dimensions = (
                    float(guide.cavecrafter_width),
                    float(guide.cavecrafter_length),
                    float(guide.cavecrafter_height),
                )
            else:
                radius = float(guide.get("cavecrafter_radius", 5.0))
                dimensions = (
                    2.0
                    * radius
                    * float(guide.get("cavecrafter_width_scale", 3.0)),
                    2.0
                    * radius
                    * float(guide.get("cavecrafter_width_scale", 3.0)),
                    2.0
                    * radius
                    * float(guide.get("cavecrafter_height_scale", 2.0)),
                )
                dimensions = tuple(
                    dimension * abs(world_scale[index])
                    for index, dimension in enumerate(dimensions)
                )
            center = tuple(guide.matrix_world.translation)
            rotation = tuple(guide.matrix_world.to_quaternion())
            width, length, height = dimensions
            noise_scale = float(
                getattr(guide, "cavecrafter_rock_noise_scale", 1.0)
            )
            shape_distortion = float(
                getattr(guide, "cavecrafter_shape_distortion", 0.4)
            )
            shape_distortion_scale = float(
                getattr(
                    guide,
                    "cavecrafter_shape_distortion_scale",
                    max(
                        min(width, length, height) * 0.225,
                        noise_scale * 0.5,
                    ),
                )
            )
            chamber_guides.append(
                (
                    center,
                    0.5 * (width * width + length * length + height * height) ** 0.5,
                    1.0,
                    1.0,
                )
            )
            room_guides.append(
                (
                    center,
                    width,
                    length,
                    height,
                    rotation,
                    noise_scale,
                    shape_distortion,
                    shape_distortion_scale,
                )
            )
    return (
        main_points,
        main_is_closed,
        secondary_guides,
        chamber_guides,
        room_guides,
    )


def _filter_entrances_covered_by_rooms(
    entrances,
    room_guides,
):
    if not room_guides:
        return entrances

    exponent = 2.0 / 0.72

    def room_contains(point, room):
        center, width, length, height, rotation = room[:5]
        local_point = (
            Quaternion(rotation).inverted()
            @ (Vector(point) - Vector(center))
        )
        half_dimensions = (
            width * 0.5,
            length * 0.5,
            height * 0.5,
        )
        return sum(
            abs(local_point[axis] / half_dimensions[axis]) ** exponent
            for axis in range(3)
        ) <= 1.0

    return [
        entrance
        for entrance in entrances
        if not any(
            room_contains(entrance[0], room) for room in room_guides
        )
    ]


class CAVECRAFTER_OT_add_guide(bpy.types.Operator):
    bl_idname = "mesh.cavecrafter_add_guide"
    bl_label = "Add Cave Guide"
    bl_options = {"REGISTER", "UNDO"}

    guide_kind: EnumProperty(
        items=(
            ("main", "Main Path", "Create the primary cave route"),
            ("branch", "Side Passage", "Create a branch from the main route"),
            ("loop", "Loop", "Create a route connecting two main-route points"),
        )
    )

    def execute(self, context):
        scene = context.scene
        existing_kinds = {
            obj.get("cavecrafter_guide_kind") for obj in scene.objects
        }
        if self.guide_kind == "main" and "main" in existing_kinds:
            self.report({"ERROR"}, "A Main Path guide already exists.")
            return {"CANCELLED"}
        if self.guide_kind != "main" and "main" not in existing_kinds:
            self.report({"ERROR"}, "Create a Main Path guide first.")
            return {"CANCELLED"}

        guide_collection = _guide_collection(scene)
        curve = bpy.data.curves.new(
            f"Cave {self.guide_kind.title()} Guide", "CURVE"
        )
        curve.dimensions = "3D"
        curve.resolution_u = 12
        curve.bevel_depth = 0.035
        curve.bevel_resolution = 1
        spline = curve.splines.new("BEZIER")
        coordinates = {
            "main": ((0, 0, 0), (5, 0, 0), (10, 0, 0)),
            "branch": ((0, 0, 0), (0, 5, 0), (3, 9, 0)),
            "loop": ((-5, 0, 0), (-5, 6, 0), (5, 6, 0), (5, 0, 0)),
        }[self.guide_kind]
        spline.bezier_points.add(len(coordinates) - 1)
        for point, coordinate in zip(spline.bezier_points, coordinates):
            point.co = coordinate
            point.handle_left_type = "AUTO"
            point.handle_right_type = "AUTO"

        guide = bpy.data.objects.new(curve.name, curve)
        guide.location = scene.cursor.location
        guide["cavecrafter_guide_kind"] = self.guide_kind
        guide_collection.objects.link(guide)
        guide.show_in_front = True
        guide.hide_render = True

        for selected_object in context.selected_objects:
            selected_object.select_set(False)
        guide.select_set(True)
        context.view_layer.objects.active = guide
        self.report(
            {"INFO"},
            "Edit the curve in the viewport; place the 3D cursor at a junction "
            "before adding branches or loops.",
        )
        return {"FINISHED"}


class CAVECRAFTER_OT_add_chamber_guide(bpy.types.Operator):
    bl_idname = "mesh.cavecrafter_add_chamber_guide"
    bl_label = "Add Chamber Volume"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        guide_collection = _guide_collection(context.scene)
        mesh = bpy.data.meshes.new("Cave Chamber Volume Bounds")
        mesh.from_pydata(
            (
                (-0.5, -0.5, -0.5),
                (0.5, -0.5, -0.5),
                (0.5, 0.5, -0.5),
                (-0.5, 0.5, -0.5),
                (-0.5, -0.5, 0.5),
                (0.5, -0.5, 0.5),
                (0.5, 0.5, 0.5),
                (-0.5, 0.5, 0.5),
            ),
            (),
            (
                (0, 3, 2, 1),
                (4, 5, 6, 7),
                (0, 1, 5, 4),
                (1, 2, 6, 5),
                (2, 3, 7, 6),
                (3, 0, 4, 7),
            ),
        )
        guide = bpy.data.objects.new("Cave Chamber Volume", mesh)
        guide.location = context.scene.cursor.location
        guide["cavecrafter_guide_kind"] = "chamber"
        guide.cavecrafter_width = 12.0
        guide.cavecrafter_length = 12.0
        guide.cavecrafter_height = 8.0
        guide.lock_scale = (True, True, True)
        guide_collection.objects.link(guide)
        guide.display_type = "WIRE"
        guide.show_in_front = True
        guide.hide_render = True

        for selected_object in context.selected_objects:
            selected_object.select_set(False)
        guide.select_set(True)
        context.view_layer.objects.active = guide
        return {"FINISHED"}


class CAVECRAFTER_PT_chamber_guide(bpy.types.Panel):
    bl_label = "Cave Chamber Volume"
    bl_idname = "CAVECRAFTER_PT_chamber_guide"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Cave Crafter"
    bl_parent_id = "CAVECRAFTER_PT_panel"

    @classmethod
    def poll(cls, context):
        obj = context.object
        return (
            obj is not None
            and obj.get("cavecrafter_guide_kind") == "chamber"
        )

    def draw(self, context):
        layout = self.layout
        guide = context.object
        if guide.type == "MESH" and hasattr(guide, "cavecrafter_width"):
            layout.prop(guide, "cavecrafter_width")
            layout.prop(guide, "cavecrafter_length")
            layout.prop(guide, "cavecrafter_height")
            layout.prop(guide, "cavecrafter_rock_noise_scale")
            layout.prop(guide, "cavecrafter_shape_distortion")
            layout.prop(guide, "cavecrafter_shape_distortion_scale")
        else:
            layout.label(text="Legacy chamber volume")
