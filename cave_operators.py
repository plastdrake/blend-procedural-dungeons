"""Cave generation operator and Blender mesh integration."""

import math

import bmesh
import bpy
from mathutils import Quaternion, Vector
from mathutils.kdtree import KDTree

from .cave_meshes import (
    _boundary_loops,
    build_cave_system_mesh,
    cap_cave_entrances,
)
from .cave_guides import (
    _filter_entrances_covered_by_rooms,
    _read_cave_guides,
)
from .cave_paths import build_guided_cave_paths, generate_cave_paths
from .cave_volumes import build_chamber_volume_mesh


def _reopen_cave_entrances(cave_object, entrances, voxel_size):
    mesh = cave_object.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.normal_update()
    if not entrances:
        if any(edge.is_boundary for edge in bm.edges):
            bm.free()
            raise ValueError("The merged cave contains an unexpected opening.")
        bm.free()
        return

    tolerance = voxel_size * 0.4
    removed_per_entrance = [0] * len(entrances)
    faces_to_remove = set()
    for face in bm.faces:
        center = face.calc_center_median()
        for index, (_, tangent, radius, cap_center) in enumerate(
            entrances
        ):
            offset = center - Vector(cap_center)
            plane_distance = offset.dot(Vector(tangent))
            radial_distance = (
                max(0.0, offset.length_squared - plane_distance * plane_distance)
                ** 0.5
            )
            if (
                abs(plane_distance) <= tolerance
                and radial_distance <= radius + voxel_size * 1.5
                and abs(face.normal.dot(Vector(tangent))) >= 0.65
            ):
                faces_to_remove.add(face)
                removed_per_entrance[index] += 1
                break

    if any(count == 0 for count in removed_per_entrance):
        bm.free()
        raise ValueError(
            "Could not reopen every cave entrance after merging. "
            "Try a smaller merge resolution."
        )

    bmesh.ops.delete(bm, geom=list(faces_to_remove), context="FACES")
    loose_vertices = [vertex for vertex in bm.verts if not vertex.link_faces]
    if loose_vertices:
        bmesh.ops.delete(bm, geom=loose_vertices, context="VERTS")

    bm.verts.index_update()
    bm.verts.ensure_lookup_table()
    mesh_vertices = [tuple(vertex.co) for vertex in bm.verts]
    mesh_faces = [
        tuple(vertex.index for vertex in face.verts) for face in bm.faces
    ]
    opening_loops = _boundary_loops(mesh_faces)
    loops_by_entrance = [[] for _ in entrances]
    for loop in opening_loops:
        center = sum(
            (Vector(mesh_vertices[index]) for index in loop),
            Vector((0.0, 0.0, 0.0)),
        ) / len(loop)
        candidates = [
            (
                (center - Vector(entrance[3])).length,
                index,
            )
            for index, entrance in enumerate(entrances)
            if (center - Vector(entrance[3])).length
            <= entrance[2] + voxel_size * 3.0
        ]
        if not candidates:
            bm.free()
            raise ValueError(
                "The merged cave has an open boundary away from an entrance."
            )
        _, entrance_index = min(candidates)
        loops_by_entrance[entrance_index].append(loop)

    bm.verts.ensure_lookup_table()
    vertex_loops_by_entrance = [
        [
            [bm.verts[index] for index in loop]
            for loop in loops
        ]
        for loops in loops_by_entrance
    ]
    for loops in vertex_loops_by_entrance:
        if not loops:
            bm.free()
            raise ValueError("Could not reopen every cave entrance.")
        for loop in sorted(loops, key=len, reverse=True)[1:]:
            center = sum(
                (vertex.co for vertex in loop),
                Vector((0.0, 0.0, 0.0)),
            ) / len(loop)
            center_vertex = bm.verts.new(center)
            for index, vertex in enumerate(loop):
                next_vertex = loop[(index + 1) % len(loop)]
                bm.faces.new((vertex, next_vertex, center_vertex))

    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


def _recalculate_face_normals(mesh):
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.normal_update()
        bm.to_mesh(mesh)
    finally:
        bm.free()
    mesh.update()


def _smooth_connection_regions(mesh, centers, radius):
    if not centers:
        return

    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bm.verts.ensure_lookup_table()
        center_tree = KDTree(len(centers))
        for index, center in enumerate(centers):
            center_tree.insert(Vector(center), index)
        center_tree.balance()

        vertex_bands = ([], [], [])
        for vertex in bm.verts:
            _, _, distance = center_tree.find(vertex.co)
            if distance >= radius:
                continue
            relative_distance = distance / radius
            if relative_distance < 0.35:
                vertex_bands[0].append(vertex)
            elif relative_distance < 0.7:
                vertex_bands[1].append(vertex)
            else:
                vertex_bands[2].append(vertex)

        for _ in range(4):
            for vertices, factor in zip(vertex_bands, (0.4, 0.25, 0.1)):
                if vertices:
                    bmesh.ops.smooth_vert(
                        bm,
                        verts=vertices,
                        factor=factor,
                        use_axis_x=True,
                        use_axis_y=True,
                        use_axis_z=True,
                    )

        bm.normal_update()
        bm.to_mesh(mesh)
    finally:
        bm.free()
    mesh.update()


def _create_rock_material(rock_sharpness):
    material = bpy.data.materials.new("Cave Rock")
    material.diffuse_color = (0.18, 0.16, 0.13, 1.0)
    material.roughness = 0.92
    material.use_nodes = True
    nodes = material.node_tree.nodes
    nodes.clear()

    output = nodes.new("ShaderNodeOutputMaterial")
    shader = nodes.new("ShaderNodeBsdfPrincipled")
    shader.inputs["Base Color"].default_value = material.diffuse_color
    shader.inputs["Roughness"].default_value = material.roughness
    material.node_tree.links.new(
        shader.outputs["BSDF"],
        output.inputs["Surface"],
    )

    geometry = nodes.new("ShaderNodeNewGeometry")
    scale_attribute = nodes.new("ShaderNodeAttribute")
    scale_attribute.attribute_name = "cave_rock_scale"
    strength_attribute = nodes.new("ShaderNodeAttribute")
    strength_attribute.attribute_name = "cave_rock_strength"
    inverse_scale = nodes.new("ShaderNodeMath")
    inverse_scale.operation = "DIVIDE"
    inverse_scale.inputs[0].default_value = 1.0
    material.node_tree.links.new(
        scale_attribute.outputs["Fac"],
        inverse_scale.inputs[1],
    )
    scaled_position = nodes.new("ShaderNodeVectorMath")
    scaled_position.operation = "SCALE"
    material.node_tree.links.new(
        geometry.outputs["Position"],
        scaled_position.inputs[0],
    )
    material.node_tree.links.new(
        inverse_scale.outputs[0],
        scaled_position.inputs["Scale"],
    )
    broad_noise = nodes.new("ShaderNodeTexNoise")
    broad_noise.inputs["Scale"].default_value = 0.8
    broad_noise.inputs["Detail"].default_value = 4.0
    broad_noise.inputs["Roughness"].default_value = min(
        0.9,
        0.5 + rock_sharpness * 0.1,
    )
    fine_noise = nodes.new("ShaderNodeTexNoise")
    fine_noise.inputs["Scale"].default_value = 3.2
    fine_noise.inputs["Detail"].default_value = 3.0
    fine_noise.inputs["Roughness"].default_value = min(
        0.9,
        0.5 + rock_sharpness * 0.1,
    )
    links = material.node_tree.links
    links.new(scaled_position.outputs["Vector"], broad_noise.inputs["Vector"])
    links.new(scaled_position.outputs["Vector"], fine_noise.inputs["Vector"])

    color_ramp = nodes.new("ShaderNodeValToRGB")
    color_ramp.color_ramp.elements[0].color = (0.07, 0.06, 0.05, 1.0)
    color_ramp.color_ramp.elements[1].color = (0.25, 0.22, 0.18, 1.0)
    links.new(broad_noise.outputs["Fac"], color_ramp.inputs["Fac"])
    color_mix = nodes.new("ShaderNodeMixRGB")
    color_mix.inputs["Color1"].default_value = material.diffuse_color
    links.new(strength_attribute.outputs["Fac"], color_mix.inputs["Fac"])
    links.new(color_ramp.outputs["Color"], color_mix.inputs["Color2"])
    links.new(color_mix.outputs["Color"], shader.inputs["Base Color"])

    bump = nodes.new("ShaderNodeBump")
    bump_strength = nodes.new("ShaderNodeMath")
    bump_strength.operation = "MULTIPLY"
    bump_strength.inputs[1].default_value = 0.8
    links.new(
        strength_attribute.outputs["Fac"],
        bump_strength.inputs[0],
    )
    bump_distance = nodes.new("ShaderNodeMath")
    bump_distance.operation = "MULTIPLY"
    bump_distance.inputs[1].default_value = 0.12
    scale_strength = nodes.new("ShaderNodeMath")
    scale_strength.operation = "MULTIPLY"
    links.new(scale_attribute.outputs["Fac"], scale_strength.inputs[0])
    links.new(strength_attribute.outputs["Fac"], scale_strength.inputs[1])
    links.new(scale_strength.outputs[0], bump_distance.inputs[0])
    max_bump_distance = nodes.new("ShaderNodeMath")
    max_bump_distance.operation = "MINIMUM"
    max_bump_distance.inputs[1].default_value = 0.5
    links.new(bump_distance.outputs[0], max_bump_distance.inputs[0])
    links.new(bump_strength.outputs[0], bump.inputs["Strength"])
    links.new(max_bump_distance.outputs[0], bump.inputs["Distance"])
    links.new(fine_noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    return material


def _smoothstep(edge0, edge1, value):
    blend = max(0.0, min(1.0, (value - edge0) / (edge1 - edge0)))
    return blend * blend * (3.0 - 2.0 * blend)


def _room_relief_data(room_guide):
    center, width, length, height, rotation, noise_scale, shape_distortion = (
        room_guide
    )
    rotation_length = math.sqrt(
        sum(component * component for component in rotation)
    )
    if rotation_length <= 1e-8:
        raise ValueError("Chamber rotation must be a non-zero quaternion.")
    quaternion = Quaternion(
        tuple(component / rotation_length for component in rotation)
    )
    return {
        "center": Vector(center),
        "half_dimensions": (width * 0.5, length * 0.5, height * 0.5),
        "inverse_rotation": quaternion.inverted(),
        "scale": noise_scale,
        "strength": max(0.0, min(shape_distortion, 1.0)),
    }


def _room_signed_distance(position, room):
    local = room["inverse_rotation"] @ (
        Vector(position) - room["center"]
    )
    half_dimensions = room["half_dimensions"]
    power = 2.0 / 0.72
    normalized = tuple(
        local[axis] / half_dimensions[axis]
        for axis in range(3)
    )
    level = sum(abs(value) ** power for value in normalized)
    gradient = tuple(
        power
        * abs(normalized[axis]) ** (power - 1.0)
        / half_dimensions[axis]
        for axis in range(3)
    )
    gradient_length = math.sqrt(sum(value * value for value in gradient))
    if gradient_length <= 1e-8:
        return -min(half_dimensions)
    return (level - 1.0) / gradient_length


def _room_portal_fade_stations(paths, rooms, tunnel_width):
    room_data = [_room_relief_data(room) for room in rooms]
    stations_by_path = [set() for _ in paths]
    fade_distance = tunnel_width * 0.75
    for path_index, path in enumerate(paths):
        for station_index, station in enumerate(path.stations):
            if any(
                abs(_room_signed_distance(station[:3], room)) <= fade_distance
                for room in room_data
            ):
                stations_by_path[path_index].add(station_index)
    return [sorted(stations) for stations in stations_by_path]


def _apply_rock_material_attributes(
    mesh,
    room_guides,
    rock_scale,
    roughness,
    merge_resolution,
):
    room_data = [_room_relief_data(room) for room in room_guides]
    scale_attribute = mesh.attributes.get("cave_rock_scale")
    if scale_attribute is not None:
        mesh.attributes.remove(scale_attribute)
    strength_attribute = mesh.attributes.get("cave_rock_strength")
    if strength_attribute is not None:
        mesh.attributes.remove(strength_attribute)
    scale_attribute = mesh.attributes.new(
        "cave_rock_scale",
        type="FLOAT",
        domain="POINT",
    )
    strength_attribute = mesh.attributes.new(
        "cave_rock_strength",
        type="FLOAT",
        domain="POINT",
    )
    influence_radius = max(merge_resolution * 4.0, 1.0)
    for vertex in mesh.vertices:
        weights = []
        for room in room_data:
            distance = abs(_room_signed_distance(vertex.co, room))
            weight = 1.0 - _smoothstep(0.0, influence_radius, distance)
            if weight > 1e-4:
                weights.append((room, weight))
        total_weight = min(1.0, sum(weight for _, weight in weights))
        if weights:
            weight_sum = sum(weight for _, weight in weights)
            room_scale = sum(
                room["scale"] * weight for room, weight in weights
            ) / weight_sum
            room_strength = sum(
                min(1.0, roughness * (0.5 + room["strength"])) * weight
                for room, weight in weights
            ) / weight_sum
            scale_attribute.data[vertex.index].value = (
                rock_scale * (1.0 - total_weight)
                + room_scale * total_weight
            )
            strength_attribute.data[vertex.index].value = (
                roughness * (1.0 - total_weight)
                + room_strength * total_weight
            )
        else:
            scale_attribute.data[vertex.index].value = rock_scale
            strength_attribute.data[vertex.index].value = roughness
    mesh.update()


class CAVECRAFTER_OT_generate(bpy.types.Operator):
    bl_idname = "mesh.cavecrafter_generate"
    bl_label = "Generate Cave System"
    bl_description = "Create a winding cave passage with wider chambers"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        settings = context.scene.cavecrafter_settings
        try:
            connection_centers = []
            if settings.generation_mode == "GUIDES":
                (
                    main_points,
                    main_is_closed,
                    secondary_guides,
                    chamber_guides,
                    room_guides,
                ) = _read_cave_guides(context.scene)
                paths = build_guided_cave_paths(
                    main_points=main_points,
                    secondary_guides=secondary_guides,
                    chamber_guides=chamber_guides,
                    tunnel_width=settings.tunnel_width,
                    max_slope_degrees=settings.max_slope,
                    closed_main_loop=(
                        settings.closed_main_loop or main_is_closed
                    ),
                )
                room_meshes = []
                for index, room_guide in enumerate(room_guides):
                    (
                        center,
                        width,
                        length,
                        height,
                        rotation,
                        rock_noise_scale,
                        _,
                    ) = room_guide
                    room_meshes.append(
                        build_chamber_volume_mesh(
                            center=center,
                            width=width,
                            length=length,
                            height=height,
                            rotation=rotation,
                            roughness=0.0,
                            seed=settings.seed + index * 1597,
                            noise_scale=rock_noise_scale,
                            shape_distortion=0.0,
                            floor_roughness=settings.floor_roughness,
                            rock_sharpness=settings.rock_sharpness,
                        )
                    )
                room_connection_fade_stations = _room_portal_fade_stations(
                    paths,
                    room_guides,
                    settings.tunnel_width,
                )
            else:
                paths = generate_cave_paths(
                    segments=settings.segments,
                    segment_length=settings.segment_length,
                    seed=settings.seed,
                    turn_angle_degrees=settings.turn_angle,
                    chamber_count=settings.chamber_count,
                    chamber_scale=settings.chamber_scale,
                    chamber_length=settings.chamber_length,
                    vertical_relief=settings.vertical_relief,
                    max_slope_degrees=settings.max_slope,
                    side_passage_count=settings.side_passage_count,
                    branch_length=settings.branch_length,
                    loop_count=settings.loop_count,
                    tunnel_width=settings.tunnel_width,
                    chamber_width_min=settings.chamber_width_min,
                    chamber_width_max=settings.chamber_width_max,
                    chamber_height_min=settings.chamber_height_min,
                    chamber_height_max=settings.chamber_height_max,
                    closed_main_loop=settings.closed_main_loop,
                )
                room_meshes = []
                room_guides = []
                room_connection_fade_stations = None
            for path_index, path in enumerate(paths):
                for main_station_index, own_station_index in path.attachments:
                    first = paths[0].stations[main_station_index][:3]
                    second = path.stations[own_station_index][:3]
                    connection_centers.append(
                        tuple(
                            (first[axis] + second[axis]) * 0.5
                            for axis in range(3)
                        )
                    )
                for (
                    target_path_index,
                    target_station_index,
                    own_station_index,
                ) in path.connections:
                    first = paths[target_path_index].stations[
                        target_station_index
                    ][:3]
                    second = path.stations[own_station_index][:3]
                    connection_centers.append(
                        tuple(
                            (first[axis] + second[axis]) * 0.5
                            for axis in range(3)
                        )
                    )
            connection_centers = list(dict.fromkeys(connection_centers))
            vertices, faces = build_cave_system_mesh(
                paths=paths,
                tunnel_width=settings.tunnel_width,
                tunnel_height=settings.tunnel_height,
                roughness=0.0,
                seed=settings.seed,
                floor_roughness=settings.floor_roughness,
                rock_scale=settings.rock_noise_scale,
                corridor_distortion=settings.corridor_distortion,
                corridor_distortion_scale=(
                    settings.corridor_distortion_scale
                ),
                rock_sharpness=settings.rock_sharpness,
                relief_fade_stations=room_connection_fade_stations,
            )
            entrances = cap_cave_entrances(
                vertices,
                faces,
                paths,
                settings.tunnel_width,
                settings.tunnel_height,
            )
            if settings.generation_mode == "GUIDES":
                entrances = _filter_entrances_covered_by_rooms(
                    entrances,
                    room_guides,
                )
                for room_vertices, room_faces in room_meshes:
                    vertex_offset = len(vertices)
                    vertices.extend(room_vertices)
                    faces.extend(
                        tuple(vertex + vertex_offset for vertex in face)
                        for face in room_faces
                    )
        except ValueError as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}

        mesh = bpy.data.meshes.new("Cave System Mesh")
        mesh.from_pydata(vertices, [], faces)
        mesh.update()
        for polygon in mesh.polygons:
            polygon.use_smooth = True

        material = _create_rock_material(
            settings.rock_sharpness,
        )
        mesh.materials.append(material)

        collection = bpy.data.collections.new("Cave System")
        context.scene.collection.children.link(collection)
        cave_object = bpy.data.objects.new("Cave System", mesh)
        collection.objects.link(cave_object)
        cave_object["cavecrafter_generated"] = True
        branch_count = sum(path.kind == "branch" for path in paths)
        loop_count = sum(path.kind == "loop" for path in paths)
        cave_object["seed"] = settings.seed
        cave_object["side_passage_count"] = branch_count
        cave_object["loop_count"] = loop_count
        cave_object["closed_main_loop"] = paths[0].closed

        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        for selected_object in context.selected_objects:
            selected_object.select_set(False)
        cave_object.select_set(True)
        context.view_layer.objects.active = cave_object
        try:
            _recalculate_face_normals(mesh)
            mesh.remesh_voxel_size = settings.merge_resolution
            result = bpy.ops.object.voxel_remesh()
            if "FINISHED" not in result:
                raise RuntimeError("Blender cancelled voxel remeshing.")
            _reopen_cave_entrances(
                cave_object,
                entrances,
                settings.merge_resolution,
            )
            _apply_rock_material_attributes(
                mesh=mesh,
                room_guides=room_guides,
                rock_scale=settings.rock_noise_scale,
                roughness=settings.roughness,
                merge_resolution=settings.merge_resolution,
            )
            _smooth_connection_regions(
                mesh,
                connection_centers,
                settings.tunnel_width * 1.5,
            )
            _recalculate_face_normals(mesh)
            sharp_edges = mesh.attributes.get("sharp_edge")
            if sharp_edges is not None:
                for sharp_edge in sharp_edges.data:
                    sharp_edge.value = False
            for polygon in mesh.polygons:
                polygon.use_smooth = True
        except (RuntimeError, ValueError) as error:
            bpy.data.objects.remove(cave_object, do_unlink=True)
            bpy.data.meshes.remove(mesh)
            bpy.data.collections.remove(collection)
            if material.users == 0:
                bpy.data.materials.remove(material)
            self.report({"ERROR"}, f"Cave merge failed: {error}")
            return {"CANCELLED"}

        for selected_object in context.selected_objects:
            selected_object.select_set(False)
        cave_object.select_set(True)
        context.view_layer.objects.active = cave_object

        if settings.generation_mode == "GUIDES":
            message = (
                f"Generated {branch_count} side passages and {loop_count} "
                "loops from guides"
            )
        else:
            message = (
                f"Generated {branch_count}/{settings.side_passage_count} "
                f"side passages, {loop_count}/{settings.loop_count} loops"
            )
        self.report({"INFO"}, message)
        return {"FINISHED"}
