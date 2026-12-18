"""Compatibility facade for Cave Crafter's Blender-independent geometry API."""


if __package__:
    from .cave_domain import CavePath, Face, Station, Vector3
    from .cave_paths import (
        SAMPLES_PER_SEGMENT,
        _catmull_rom,
        _has_route_clearance,
        _has_self_clearance,
        _horizontal_lateral,
        _interpolated_chamber_scales,
        _make_loop,
        _opening_half_span,
        _opening_side,
        _opening_side_toward,
        _route_distances,
        _sample_route,
        _unit_tangent,
        build_guided_cave_paths,
        generate_cave_paths,
        generate_stations,
    )
else:
    from cave_domain import CavePath, Face, Station, Vector3
    from cave_paths import (
        SAMPLES_PER_SEGMENT,
        _catmull_rom,
        _has_route_clearance,
        _has_self_clearance,
        _horizontal_lateral,
        _interpolated_chamber_scales,
        _make_loop,
        _opening_half_span,
        _opening_side,
        _opening_side_toward,
        _route_distances,
        _sample_route,
        _unit_tangent,
        build_guided_cave_paths,
        generate_cave_paths,
        generate_stations,
    )


if __package__:
    from .cave_meshes import (
        ARCH_SEGMENTS,
        FLOOR_SEGMENTS,
        PORTAL_HEIGHT_SCALE,
        WALL_SEGMENTS,
        _boundary_loops,
        _bridge_boundary_loops,
        _loop_centroid,
        _loop_perimeter_parameters,
        append_cave_entrance_extension,
        build_cave_mesh,
        build_cave_system_mesh,
        cap_cave_entrances,
    )
else:
    from cave_meshes import (
        ARCH_SEGMENTS,
        FLOOR_SEGMENTS,
        PORTAL_HEIGHT_SCALE,
        WALL_SEGMENTS,
        _boundary_loops,
        _bridge_boundary_loops,
        _loop_centroid,
        _loop_perimeter_parameters,
        append_cave_entrance_extension,
        build_cave_mesh,
        build_cave_system_mesh,
        cap_cave_entrances,
    )


if __package__:
    from .cave_volumes import (
        _icosphere,
        build_boulder_mesh,
        build_chamber_volume_mesh,
    )
else:
    from cave_volumes import (
        _icosphere,
        build_boulder_mesh,
        build_chamber_volume_mesh,
    )

# Keep pickles and reprs created through the former module path resolvable.
if __package__:
    _FACADE_MODULE = __package__ + ".cave_geometry"
else:
    _FACADE_MODULE = "cave_geometry"
Station.__module__ = _FACADE_MODULE
CavePath.__module__ = _FACADE_MODULE
