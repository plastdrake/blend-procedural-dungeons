"""Blender 5.2 room and tunnel merge checks for Cave Crafter."""

import importlib
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT.parent))
addon = importlib.import_module(PROJECT_ROOT.name)
operator_module = importlib.import_module(
    PROJECT_ROOT.name + ".cave_operators"
)
guide_module = importlib.import_module(PROJECT_ROOT.name + ".cave_guides")
path_module = importlib.import_module(PROJECT_ROOT.name + ".cave_paths")


def require(condition, message):
    if not condition:
        raise AssertionError(message)


bpy.ops.wm.read_factory_settings(use_empty=True)
addon.register()
try:
    scene = bpy.context.scene
    settings = scene.cavecrafter_settings
    settings.generation_mode = "GUIDES"
    settings.roughness = 0.5
    settings.corridor_distortion = 5.0
    require(
        settings.corridor_distortion == 5.0,
        "Maximum corridor distortion was clamped.",
    )
    settings.corridor_distortion_scale = 0.25
    settings.merge_resolution = 0.25
    settings.floor_roughness = 0.35
    settings.rock_sharpness = 1.5

    require(
        bpy.ops.mesh.cavecrafter_add_guide(guide_kind="main") == {"FINISHED"},
        "Main guide creation failed.",
    )
    scene.cursor.location = (5.0, 0.0, 0.0)
    require(
        bpy.ops.mesh.cavecrafter_add_chamber_guide() == {"FINISHED"},
        "Room volume creation failed.",
    )
    room = bpy.context.object
    room.cavecrafter_width = 8.0
    room.cavecrafter_length = 8.0
    room.cavecrafter_height = 8.0
    require(
        bpy.ops.mesh.cavecrafter_add_guide(guide_kind="branch") == {"FINISHED"},
        "Branch guide creation failed.",
    )

    (
        main_points,
        main_is_closed,
        secondary_guides,
        chamber_guides,
        room_guides,
    ) = guide_module._read_cave_guides(scene)
    paths = path_module.build_guided_cave_paths(
        main_points=main_points,
        secondary_guides=secondary_guides,
        chamber_guides=chamber_guides,
        tunnel_width=settings.tunnel_width,
        max_slope_degrees=settings.max_slope,
        closed_main_loop=settings.closed_main_loop or main_is_closed,
    )
    fade_points = operator_module._room_connection_fade_points(
        paths,
        room_guides[0],
        settings.tunnel_width,
    )
    connection_centers = [point for _, point, _ in fade_points]
    for path in paths:
        for main_station_index, own_station_index in path.attachments:
            first = paths[0].stations[main_station_index][:3]
            second = path.stations[own_station_index][:3]
            connection_centers.append(
                tuple((first[axis] + second[axis]) * 0.5 for axis in range(3))
            )
        for target_path_index, target_station_index, own_station_index in (
            path.connections
        ):
            first = paths[target_path_index].stations[target_station_index][:3]
            second = path.stations[own_station_index][:3]
            connection_centers.append(
                tuple((first[axis] + second[axis]) * 0.5 for axis in range(3))
            )
    connection_centers = list(dict.fromkeys(connection_centers))
    require(
        len(fade_points) >= 2,
        "The room openings did not receive rock-relief fade points.",
    )

    require(
        bpy.ops.mesh.cavecrafter_generate() == {"FINISHED"},
        "Guide-based room generation failed.",
    )
    cave = bpy.context.view_layer.objects.active
    require(cave is not None and cave.name == "Cave System", "Cave mesh missing.")

    bm = bmesh.new()
    try:
        bm.from_mesh(cave.data)
        bm.normal_update()
        interior_nonmanifold_edges = [
            edge
            for edge in bm.edges
            if not edge.is_manifold and not edge.is_boundary
        ]
        inconsistent_edges = [
            edge
            for edge in bm.edges
            if edge.is_manifold and not edge.is_contiguous
        ]
        require(
            not interior_nonmanifold_edges,
            "The merged room has non-manifold interior edges.",
        )
        require(
            not inconsistent_edges,
            "The merged room contains inconsistently wound faces.",
        )
        remaining_vertices = set(bm.verts)
        component_count = 0
        while remaining_vertices:
            component_count += 1
            pending = [remaining_vertices.pop()]
            while pending:
                vertex = pending.pop()
                for edge in vertex.link_edges:
                    neighbor = edge.other_vert(vertex)
                    if neighbor in remaining_vertices:
                        remaining_vertices.remove(neighbor)
                        pending.append(neighbor)
        require(
            component_count == 1,
            "The main tunnel, branch, and room are not a single connected mesh.",
        )
        require(
            any(edge.is_boundary for edge in bm.edges),
            "The external cave entrance was not preserved.",
        )
        require(
            all(face.calc_area() > 1e-8 for face in bm.faces),
            "The merged room contains degenerate faces.",
        )
        if hasattr(cave.data, "set_sharp_from_angle"):
            sharp_edges = cave.data.attributes.get("sharp_edge")
            require(
                sharp_edges is not None
                and any(edge.value for edge in sharp_edges.data),
                "The merged room has no angle-marked rock facets.",
            )
            nearby_sharp_edges = 0
            for edge_index, edge in enumerate(cave.data.edges):
                if not sharp_edges.data[edge_index].value:
                    continue
                edge_center = (
                    cave.data.vertices[edge.vertices[0]].co
                    + cave.data.vertices[edge.vertices[1]].co
                ) * 0.5
                if any(
                    (edge_center - Vector(center)).length
                    < settings.tunnel_width * 1.5
                    for center in connection_centers
                ):
                    nearby_sharp_edges += 1
            require(
                nearby_sharp_edges == 0,
                "The connected room contains marked sharp edges at joins.",
            )
    finally:
        bm.free()
finally:
    addon.unregister()

print("ROOM_MERGE_SMOKE_PASS")
