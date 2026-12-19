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

        for _ in range(3):
            for vertices, factor in zip(vertex_bands, (0.3, 0.2, 0.1)):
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


def _clear_connection_sharp_edges(mesh, centers, radius):
    sharp_edges = mesh.attributes.get("sharp_edge")
    if not centers or sharp_edges is None:
        return

    center_tree = KDTree(len(centers))
    for index, center in enumerate(centers):
        center_tree.insert(Vector(center), index)
    center_tree.balance()
    for edge_index, edge in enumerate(mesh.edges):
        first = mesh.vertices[edge.vertices[0]].co
        second = mesh.vertices[edge.vertices[1]].co
        edge_center = (first + second) * 0.5
        if center_tree.find(edge_center)[2] < radius:
            sharp_edges.data[edge_index].value = False


def _room_connection_fade_points(paths, room_guide, tunnel_width):
    center, width, length, height, rotation, _, shape_distortion = room_guide
    half_dimensions = (width * 0.5, length * 0.5, height * 0.5)
    inverse_rotation = Quaternion(rotation).inverted()
    exponent = 0.72 + 0.18 * max(0.0, min(shape_distortion, 1.0))

    def boundary_distance(position):
        local = inverse_rotation @ (Vector(position) - Vector(center))
        return sum(
            abs(local[axis] / half_dimensions[axis]) ** (2.0 / exponent)
            for axis in range(3)
        ) - 1.0

    crossing_points = []
    fade_radius = tunnel_width * 1.5
    minimum_separation = tunnel_width * 0.25
    for path_index, path in enumerate(paths):
        path_crossing_points = []
        station_count = len(path.stations)
        segment_count = station_count if path.closed else station_count - 1
        for segment_index in range(segment_count):
            start = Vector(path.stations[segment_index][:3])
            end = Vector(path.stations[(segment_index + 1) % station_count][:3])
            sample_step = min(half_dimensions) * 0.5
            sample_count = max(
                4,
                math.ceil((end - start).length / sample_step),
            )
            previous_t = 0.0
            previous_distance = boundary_distance(start)
            for sample_index in range(1, sample_count + 1):
                current_t = sample_index / sample_count
                current = start.lerp(end, current_t)
                current_distance = boundary_distance(current)
                if abs(previous_distance) <= 1e-8:
                    crossing_t = previous_t
                elif abs(current_distance) <= 1e-8:
                    crossing_t = current_t
                elif previous_distance * current_distance < 0.0:
                    blend = previous_distance / (
                        previous_distance - current_distance
                    )
                    crossing_t = previous_t + (
                        current_t - previous_t
                    ) * blend
                else:
                    crossing_t = None
                if crossing_t is not None:
                    crossing = start.lerp(end, crossing_t)
                    if all(
                        (crossing - Vector(existing)).length
                        >= minimum_separation
                        for existing in path_crossing_points
                    ):
                        path_crossing_points.append(tuple(crossing))
                previous_t = current_t
                previous_distance = current_distance
        crossing_points.extend(
            (path_index, point) for point in path_crossing_points
        )

    return [
        (path_index, point, fade_radius)
        for path_index, point in crossing_points
    ]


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
                room_connection_fade_stations = [set() for _ in paths]
                for index, room_guide in enumerate(room_guides):
                    (
                        center,
                        width,
                        length,
                        height,
                        rotation,
                        rock_noise_scale,
                        shape_distortion,
                    ) = room_guide
                    connection_fade_points = _room_connection_fade_points(
                        paths,
                        room_guide,
                        settings.tunnel_width,
                    )
                    for path_index, point, _ in connection_fade_points:
                        connection_centers.append(point)
                        nearest_station = min(
                            range(len(paths[path_index].stations)),
                            key=lambda station_index: math.dist(
                                paths[path_index].stations[station_index][:3],
                                point,
                            ),
                        )
                        room_connection_fade_stations[path_index].add(
                            nearest_station
                        )
                    room_meshes.append(
                        build_chamber_volume_mesh(
                            center=center,
                            width=width,
                            length=length,
                            height=height,
                            rotation=rotation,
                            roughness=settings.roughness,
                            seed=settings.seed + index * 1597,
                            noise_scale=rock_noise_scale,
                            shape_distortion=shape_distortion,
                            floor_roughness=settings.floor_roughness,
                            rock_sharpness=settings.rock_sharpness,
                            noise_fade_points=[
                                (point, radius)
                                for _, point, radius in connection_fade_points
                            ],
                        )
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
                roughness=settings.roughness,
                seed=settings.seed,
                floor_roughness=settings.floor_roughness,
                rock_scale=settings.rock_noise_scale,
                corridor_distortion=settings.corridor_distortion,
                corridor_distortion_scale=(
                    settings.corridor_distortion_scale
                ),
                rock_sharpness=settings.rock_sharpness,
                relief_fade_stations=(
                    [
                        sorted(stations)
                        for stations in room_connection_fade_stations
                    ]
                    if room_connection_fade_stations is not None
                    else None
                ),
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
            _smooth_connection_regions(
                mesh,
                connection_centers,
                settings.tunnel_width * 1.5,
            )
            _recalculate_face_normals(mesh)
            if hasattr(mesh, "set_sharp_from_angle"):
                mesh.set_sharp_from_angle(angle=math.radians(90.0))
                _clear_connection_sharp_edges(
                    mesh,
                    connection_centers,
                    settings.tunnel_width * 1.5,
                )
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
