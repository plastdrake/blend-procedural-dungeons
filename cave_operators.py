"""Cave generation operator and Blender mesh integration."""

import math

import bmesh
import bpy
from mathutils import Quaternion, Vector
from mathutils.bvhtree import BVHTree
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
from .cave_noise import RockNoiseField
from .cave_volumes import build_chamber_volume_mesh


POST_MERGE_RELIEF_FRACTION = 0.9
RELIEF_NOISE_ATTEMPTS = 3
RELIEF_RETRY_SEED_STEP = 104729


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

    tolerance = voxel_size * 1.25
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
            loop_vertices = set(loop)
            boundary_edges = {
                edge
                for vertex in loop
                for edge in vertex.link_edges
                if edge.is_boundary
                and edge.other_vert(vertex) in loop_vertices
            }
            if not boundary_edges:
                bm.free()
                raise ValueError("Could not cap an extra cave opening.")
            fill_result = bmesh.ops.holes_fill(
                bm,
                edges=list(boundary_edges),
                sides=0,
            )
            if not fill_result["faces"]:
                bm.free()
                raise ValueError("Could not cap an extra cave opening.")

    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


def _recalculate_face_normals(mesh, flip=False):
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        if flip:
            bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
        bm.normal_update()
        bm.to_mesh(mesh)
    finally:
        bm.free()
    mesh.update()


def _smooth_connection_regions(
    mesh,
    centers,
    radius,
    strength=1.0,
    iterations=4,
):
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

        for _ in range(iterations):
            for vertices, base_factor in zip(
                vertex_bands,
                (0.4, 0.25, 0.1),
            ):
                if vertices:
                    bmesh.ops.smooth_vert(
                        bm,
                        verts=vertices,
                        factor=min(0.9, base_factor * strength),
                        use_axis_x=True,
                        use_axis_y=True,
                        use_axis_z=True,
                    )

        bm.normal_update()
        bm.to_mesh(mesh)
    finally:
        bm.free()
    mesh.update()


def _segment_triangle_intersection(start, end, triangle, epsilon):
    direction = end - start
    first, second, third = triangle
    edge_one = second - first
    edge_two = third - first
    cross = direction.cross(edge_two)
    determinant = edge_one.dot(cross)
    if abs(determinant) <= epsilon:
        return None

    inverse_determinant = 1.0 / determinant
    offset = start - first
    barycentric_u = inverse_determinant * offset.dot(cross)
    if barycentric_u < -epsilon or barycentric_u > 1.0 + epsilon:
        return None

    cross_offset = offset.cross(edge_one)
    barycentric_v = inverse_determinant * direction.dot(cross_offset)
    if (
        barycentric_v < -epsilon
        or barycentric_u + barycentric_v > 1.0 + epsilon
    ):
        return None

    segment_fraction = inverse_determinant * edge_two.dot(cross_offset)
    if segment_fraction < -epsilon or segment_fraction > 1.0 + epsilon:
        return None
    return start + direction * segment_fraction


def _face_intersection_center(first_face, second_face, merge_resolution):
    epsilon = max(1e-8, merge_resolution * 1e-5)
    first_vertices = [vertex.co.copy() for vertex in first_face.verts]
    second_vertices = [vertex.co.copy() for vertex in second_face.verts]
    first_triangles = [
        (first_vertices[0], first_vertices[index], first_vertices[index + 1])
        for index in range(1, len(first_vertices) - 1)
    ]
    second_triangles = [
        (
            second_vertices[0],
            second_vertices[index],
            second_vertices[index + 1],
        )
        for index in range(1, len(second_vertices) - 1)
    ]
    intersection_points = []
    for first_triangle in first_triangles:
        for second_triangle in second_triangles:
            for triangle, other in (
                (first_triangle, second_triangle),
                (second_triangle, first_triangle),
            ):
                for edge_index in range(3):
                    point = _segment_triangle_intersection(
                        triangle[edge_index],
                        triangle[(edge_index + 1) % 3],
                        other,
                        epsilon,
                    )
                    if point is not None and all(
                        (point - existing).length > epsilon * 4.0
                        for existing in intersection_points
                    ):
                        intersection_points.append(point)

    if len(intersection_points) < 2:
        return None
    if max(
        (point - intersection_points[0]).length
        for point in intersection_points[1:]
    ) <= epsilon * 4.0:
        return None
    return sum(intersection_points, Vector((0.0, 0.0, 0.0))) / len(
        intersection_points
    )


def _surface_intersection_centers(mesh, merge_resolution):
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bm.normal_update()
        bm.faces.ensure_lookup_table()
        bm.faces.index_update()
        tree = BVHTree.FromBMesh(bm)
        pairs = [
            (first, second)
            for first, second in tree.overlap(tree)
            if first < second
            and not set(bm.faces[first].verts).intersection(
                bm.faces[second].verts
            )
        ]
        centers = []
        separation = merge_resolution * 2.0
        for first, second in pairs:
            intersection_center = _face_intersection_center(
                bm.faces[first],
                bm.faces[second],
                merge_resolution,
            )
            if intersection_center is None:
                continue
            center = intersection_center
            if all(
                (center - Vector(existing)).length >= separation
                for existing in centers
            ):
                centers.append(tuple(center))
        return centers
    finally:
        bm.free()


def _repair_surface_intersections(
    cave_object,
    merge_resolution,
    tunnel_width,
):
    mesh = cave_object.data
    for _ in range(5):
        centers = _surface_intersection_centers(
            mesh,
            merge_resolution,
        )
        if not centers:
            return 0
        _smooth_connection_regions(
            mesh,
            centers,
            max(merge_resolution * 4.0, tunnel_width * 0.5),
        )
        _recalculate_face_normals(mesh)
        mesh.remesh_voxel_size = merge_resolution
        result = bpy.ops.object.voxel_remesh()
        if "FINISHED" not in result:
            raise RuntimeError(
                "Blender cancelled self-intersection repair remeshing."
            )

    remaining = _surface_intersection_centers(mesh, merge_resolution)
    for fallback_pass in range(3):
        if not remaining:
            break
        _smooth_connection_regions(
            mesh,
            remaining,
            max(
                merge_resolution * (8.0 + fallback_pass * 2.0),
                tunnel_width * (1.0 + fallback_pass * 0.25),
            ),
            strength=1.75 + fallback_pass * 0.25,
            iterations=8 + fallback_pass * 2,
        )
        _recalculate_face_normals(mesh)
        mesh.remesh_voxel_size = merge_resolution
        result = bpy.ops.object.voxel_remesh()
        if "FINISHED" not in result:
            raise RuntimeError(
                "Blender cancelled final localized intersection repair."
            )
        remaining = _surface_intersection_centers(mesh, merge_resolution)
    return len(remaining)


def _room_connection_fade_points(paths, room_guide, tunnel_width):
    (
        center,
        width,
        length,
        height,
        rotation,
        _,
        shape_distortion,
        _,
    ) = room_guide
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


def _room_noise_data(room_guides, seed, sharpness):
    rooms = []
    for index, room_guide in enumerate(room_guides):
        (
            center,
            width,
            length,
            height,
            rotation,
            noise_scale,
            shape_distortion,
            shape_scale,
        ) = room_guide
        half_dimensions = (width * 0.5, length * 0.5, height * 0.5)
        rotation_length = math.sqrt(
            sum(component * component for component in rotation)
        )
        if rotation_length <= 1e-8:
            raise ValueError("Chamber rotation must be a non-zero quaternion.")
        quaternion = Quaternion(
            tuple(component / rotation_length for component in rotation)
        )
        rooms.append(
            {
                "center": Vector(center),
                "half_dimensions": half_dimensions,
                "inverse_rotation": quaternion.inverted(),
                "noise_scale": noise_scale,
                "shape_scale": shape_scale,
                "shape_displacement_limit": (
                    shape_scale
                    * 0.05
                    * max(0.0, min(shape_distortion, 100.0))
                ),
                "shape_distortion": max(
                    0.0,
                    min(shape_distortion, 100.0),
                ),
                "noise": RockNoiseField(
                    noise_scale,
                    seed + index * 1597,
                    sharpness,
                ),
                "shape_noise": RockNoiseField(
                    shape_scale,
                    (seed + index * 1597) ^ 0x3C6EF372,
                    sharpness,
                ),
            }
        )
    return rooms


def _room_surface_distance(position, room):
    local = room["inverse_rotation"] @ (
        Vector(position) - room["center"]
    )
    half_dimensions = room["half_dimensions"]
    exponent = 0.72 + 0.18 * min(room["shape_distortion"], 1.0)
    power = 2.0 / exponent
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
        return -min(half_dimensions), local, normalized
    return (level - 1.0) / gradient_length, local, normalized


def _smoothstep(edge0, edge1, value):
    blend = max(0.0, min(1.0, (value - edge0) / (edge1 - edge0)))
    return blend * blend * (3.0 - 2.0 * blend)


def _apply_geometric_rock_relief(
    mesh,
    room_guides,
    roughness,
    seed,
    rock_scale,
    rock_sharpness,
    tunnel_width,
    tunnel_height,
    merge_resolution,
    connection_centers=None,
    surface_smoothing=0.0,
):
    if (
        roughness <= 0.0
        and not any(guide[6] > 0.0 for guide in room_guides)
        and surface_smoothing <= 0.0
    ):
        return

    rooms = _room_noise_data(room_guides, seed, rock_sharpness)
    global_noise = RockNoiseField(rock_scale, seed, rock_sharpness)
    influence_radius = max(merge_resolution * 4.0, 1.0)
    displacement_limit = min(tunnel_width * 0.5, tunnel_height) * 0.3
    connection_tree = None
    if connection_centers:
        connection_tree = KDTree(len(connection_centers))
        for index, center in enumerate(connection_centers):
            connection_tree.insert(Vector(center), index)
        connection_tree.balance()

    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.normal_update()

        displacements = []
        for vertex in bm.verts:
            position = vertex.co.copy()
            normal = vertex.normal.copy()
            global_amplitude = min(
                rock_scale * POST_MERGE_RELIEF_FRACTION * roughness,
                displacement_limit,
            )
            displacement = (
                global_noise.sample(*position) * global_amplitude
            )
            world_floor_blend = _smoothstep(0.3, 0.7, -normal.z)
            displacement *= 1.0 - world_floor_blend
            room_shape_displacement = 0.0
            room_weights = []
            room_displacements = []
            room_shape_displacements = []
            room_displacement_limits = []
            effective_displacement_limit = displacement_limit
            for room in rooms:
                distance, local, normalized = _room_surface_distance(
                    position,
                    room,
                )
                weight = 1.0 - _smoothstep(
                    0.0,
                    influence_radius,
                    abs(distance),
                )
                if weight <= 1e-4:
                    continue
                room_scale = room["noise_scale"]
                room_amplitude = min(
                    room_scale * POST_MERGE_RELIEF_FRACTION * roughness,
                    displacement_limit,
                    min(room["half_dimensions"]) * 0.3,
                )
                room_floor_blend = _smoothstep(
                    0.5,
                    0.8,
                    -normalized[2],
                )
                room_weights.append(weight)
                room_displacement_limits.append(
                    max(
                        displacement_limit,
                        room["shape_displacement_limit"],
                    )
                )
                room_displacements.append(
                    room["noise"].sample(*position)
                    * room_amplitude
                    * (1.0 - 0.9 * room_floor_blend)
                )
                normalized_radius = max(abs(value) for value in normalized)
                shape_noise = room["shape_noise"].sample(
                    local.x,
                    local.y,
                    local.z,
                )
                shape_amplitude = room["shape_displacement_limit"]
                shape_envelope = 0.6 + 0.4 * max(
                    0.0,
                    1.0 - normalized_radius**4,
                )
                room_shape_displacements.append(
                    shape_noise
                    * shape_amplitude
                    * shape_envelope
                    * (1.0 - 0.9 * room_floor_blend)
                )

            if room_weights:
                total_weight = min(1.0, sum(room_weights))
                weight_sum = sum(room_weights)
                room_displacement = sum(
                    value * weight
                    for value, weight in zip(
                        room_displacements,
                        room_weights,
                    )
                ) / weight_sum
                shape_displacement = sum(
                    value * weight
                    for value, weight in zip(
                        room_shape_displacements,
                        room_weights,
                    )
                ) / weight_sum
                room_shape_displacement = shape_displacement * total_weight
                room_displacement_limit = sum(
                    value * weight
                    for value, weight in zip(
                        room_displacement_limits,
                        room_weights,
                    )
                ) / weight_sum
                effective_displacement_limit = (
                    displacement_limit * (1.0 - total_weight)
                    + room_displacement_limit * total_weight
                )
                displacement = (
                    displacement * (1.0 - total_weight)
                    + room_displacement * total_weight
                    + shape_displacement * total_weight
                )

            if connection_tree is not None:
                _, _, distance_to_connection = connection_tree.find(position)
                connection_fade = _smoothstep(
                    0.0,
                    max(merge_resolution * 4.0, tunnel_width * 0.75),
                    distance_to_connection,
                )
                displacement *= connection_fade
                room_shape_displacement *= connection_fade
            displacement = max(
                -effective_displacement_limit,
                min(effective_displacement_limit, displacement),
            )
            room_shape_displacement = max(
                -effective_displacement_limit,
                min(effective_displacement_limit, room_shape_displacement),
            )
            displacements.append(
                (
                    position,
                    normal,
                    displacement - room_shape_displacement,
                    room_shape_displacement,
                )
            )

        for vertex, (position, normal, displacement, _) in zip(
            bm.verts,
            displacements,
        ):
            vertex.co = position + normal * displacement

        if surface_smoothing > 0.0:
            factor = 0.45 * surface_smoothing
            iterations = max(1, round(6.0 * surface_smoothing))
            for _ in range(iterations):
                bmesh.ops.smooth_vert(
                    bm,
                    verts=list(bm.verts),
                    factor=factor,
                    use_axis_x=True,
                    use_axis_y=True,
                    use_axis_z=True,
                )

        bm.normal_update()
        for vertex, (_, _, _, shape_displacement) in zip(
            bm.verts,
            displacements,
        ):
            vertex.co += vertex.normal * shape_displacement
        bm.normal_update()

        bm.to_mesh(mesh)
    finally:
        bm.free()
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
                room_connection_fade_stations = [set() for _ in paths]
                for index, room_guide in enumerate(room_guides):
                    (
                        center,
                        width,
                        length,
                        height,
                        rotation,
                        rock_noise_scale,
                        _,
                        _,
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
                            roughness=0.0,
                            seed=settings.seed + index * 1597,
                            noise_scale=rock_noise_scale,
                            shape_distortion=0.0,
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

            def build_candidate_geometry(seed):
                candidate_vertices, candidate_faces = build_cave_system_mesh(
                    paths=paths,
                    tunnel_width=settings.tunnel_width,
                    tunnel_height=settings.tunnel_height,
                    roughness=0.0,
                    seed=seed,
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
                candidate_entrances = cap_cave_entrances(
                    candidate_vertices,
                    candidate_faces,
                    paths,
                    settings.tunnel_width,
                    settings.tunnel_height,
                )
                if settings.generation_mode == "GUIDES":
                    candidate_entrances = _filter_entrances_covered_by_rooms(
                        candidate_entrances,
                        room_guides,
                    )
                    for room_vertices, room_faces in room_meshes:
                        vertex_offset = len(candidate_vertices)
                        candidate_vertices.extend(room_vertices)
                        candidate_faces.extend(
                            tuple(vertex + vertex_offset for vertex in face)
                            for face in room_faces
                        )
                return (
                    candidate_vertices,
                    candidate_faces,
                    candidate_entrances,
                )

            vertices, faces, entrances = build_candidate_geometry(settings.seed)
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
            for attempt_index in range(RELIEF_NOISE_ATTEMPTS):
                candidate_seed = (
                    settings.seed
                    + attempt_index * RELIEF_RETRY_SEED_STEP
                )
                if attempt_index:
                    vertices, faces, entrances = build_candidate_geometry(
                        candidate_seed
                    )
                    candidate_mesh = bpy.data.meshes.new(
                        "Cave System Mesh"
                    )
                    candidate_mesh.from_pydata(vertices, [], faces)
                    candidate_mesh.materials.append(material)
                    candidate_mesh.update()
                    previous_mesh = cave_object.data
                    cave_object.data = candidate_mesh
                    mesh = candidate_mesh
                    if previous_mesh.users == 0:
                        bpy.data.meshes.remove(previous_mesh)

                for polygon in mesh.polygons:
                    polygon.use_smooth = True
                _recalculate_face_normals(mesh)
                mesh.remesh_voxel_size = settings.merge_resolution
                result = bpy.ops.object.voxel_remesh()
                if "FINISHED" not in result:
                    raise RuntimeError("Blender cancelled voxel remeshing.")
                _smooth_connection_regions(
                    mesh,
                    connection_centers,
                    settings.tunnel_width * 1.5,
                )
                _recalculate_face_normals(mesh)
                _apply_geometric_rock_relief(
                    mesh=mesh,
                    room_guides=room_guides,
                    roughness=settings.roughness,
                    seed=candidate_seed,
                    rock_scale=settings.rock_noise_scale,
                    rock_sharpness=settings.rock_sharpness,
                    tunnel_width=settings.tunnel_width,
                    tunnel_height=settings.tunnel_height,
                    merge_resolution=settings.merge_resolution,
                    connection_centers=list(
                        dict.fromkeys(
                            connection_centers
                            + [entrance[3] for entrance in entrances]
                        )
                    ),
                    surface_smoothing=settings.rock_surface_smoothing,
                )
                intersection_count = _repair_surface_intersections(
                    cave_object,
                    settings.merge_resolution,
                    settings.tunnel_width,
                )
                if intersection_count == 0:
                    break
            else:
                raise RuntimeError(
                    "The cave still contains "
                    f"{intersection_count} intersecting surface regions "
                    f"after {RELIEF_NOISE_ATTEMPTS} noise patterns and "
                    "automatic local repairs."
                )

            _reopen_cave_entrances(
                cave_object,
                entrances,
                settings.merge_resolution,
            )
            _recalculate_face_normals(mesh, flip=True)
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
