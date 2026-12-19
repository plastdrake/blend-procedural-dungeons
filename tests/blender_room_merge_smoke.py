"""Blender 5.2 room and tunnel merge checks for Cave Crafter."""

import importlib
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils.bvhtree import BVHTree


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
    settings.roughness = 0.89
    settings.corridor_distortion = 5.0
    require(
        settings.corridor_distortion == 5.0,
        "Maximum corridor distortion was clamped.",
    )
    settings.corridor_distortion_scale = 14.0
    settings.merge_resolution = 0.25
    settings.floor_roughness = 0.56
    settings.rock_noise_scale = 2.07
    settings.rock_sharpness = 1.43

    require(
        bpy.ops.mesh.cavecrafter_add_guide(guide_kind="main") == {"FINISHED"},
        "Main guide creation failed.",
    )
    main_guide = bpy.context.object
    main_guide.data.splines[0].bezier_points[-1].co = (10.0, 3.0, 0.0)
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
        bm.faces.ensure_lookup_table()
        tree = BVHTree.FromBMesh(bm)
        overlapping_faces = [
            (first, second)
            for first, second in tree.overlap(tree)
            if first < second
            and not set(bm.faces[first].verts).intersection(
                bm.faces[second].verts
            )
        ]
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
        require(
            not overlapping_faces,
            "The merged cave has intersecting nonadjacent faces.",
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
        sharp_edges = cave.data.attributes.get("sharp_edge")
        require(
            sharp_edges is None
            or not any(edge.value for edge in sharp_edges.data),
            "The merged room contains marked sharp edges.",
        )
    finally:
        bm.free()
finally:
    addon.unregister()

print("ROOM_MERGE_SMOKE_PASS")
