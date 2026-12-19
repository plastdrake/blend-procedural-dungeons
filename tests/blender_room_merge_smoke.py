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
    room.cavecrafter_rock_noise_scale = 4.0
    room.cavecrafter_shape_distortion = 1.0
    scene.cursor.location = (7.0, 0.0, 0.0)
    require(
        bpy.ops.mesh.cavecrafter_add_chamber_guide() == {"FINISHED"},
        "Overlapping room volume creation failed.",
    )
    second_room = bpy.context.object
    second_room.cavecrafter_width = 8.0
    second_room.cavecrafter_length = 8.0
    second_room.cavecrafter_height = 8.0
    second_room.cavecrafter_rock_noise_scale = 4.0
    second_room.cavecrafter_shape_distortion = 1.0
    scene.cursor.location = (5.0, 0.0, 0.0)
    require(
        bpy.ops.mesh.cavecrafter_add_guide(guide_kind="branch") == {"FINISHED"},
        "Branch guide creation failed.",
    )

    require(
        bpy.ops.mesh.cavecrafter_generate() == {"FINISHED"},
        "Guide-based room generation failed.",
    )
    cave = bpy.context.view_layer.objects.active
    require(cave is not None and cave.name == "Cave System", "Cave mesh missing.")
    rock_material = cave.data.materials[0]
    rock_nodes = rock_material.node_tree.nodes
    attribute_names = {
        node.attribute_name
        for node in rock_nodes
        if node.bl_idname == "ShaderNodeAttribute"
    }
    bump = next(
        (node for node in rock_nodes if node.bl_idname == "ShaderNodeBump"),
        None,
    )
    shader = next(
        (
            node
            for node in rock_nodes
            if node.bl_idname == "ShaderNodeBsdfPrincipled"
        ),
        None,
    )
    require(
        bump is not None
        and shader is not None
        and shader.inputs["Normal"].is_linked,
        "The generated rock material is missing its texture bump.",
    )
    require(
        {"cave_rock_scale", "cave_rock_strength"}.issubset(attribute_names),
        "The generated rock material is not using the cave's room attributes.",
    )
    rock_scale_attribute = cave.data.attributes.get("cave_rock_scale")
    rock_strength_attribute = cave.data.attributes.get("cave_rock_strength")
    require(
        rock_scale_attribute is not None
        and rock_scale_attribute.domain == "POINT"
        and len(rock_scale_attribute.data) == len(cave.data.vertices),
        "The generated cave is missing its per-vertex rock scale.",
    )
    require(
        rock_strength_attribute is not None
        and rock_strength_attribute.domain == "POINT"
        and len(rock_strength_attribute.data) == len(cave.data.vertices),
        "The generated cave is missing its per-vertex rock strength.",
    )
    require(
        max(item.value for item in rock_scale_attribute.data)
        > settings.rock_noise_scale,
        "Room rock scales were not preserved on the merged surface.",
    )
    require(
        max(item.value for item in rock_strength_attribute.data)
        > settings.roughness,
        "Room shape distortion did not affect the merged surface texture.",
    )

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
