"""Cave Crafter Blender extension."""

from .cave_geometry import (
    _boundary_loops,
    build_chamber_volume_mesh,
    build_cave_system_mesh,
    build_guided_cave_paths,
    cap_cave_entrances,
    generate_cave_paths,
)
from .cave_guides import (
    GUIDE_COLLECTION_NAME,
    CAVECRAFTER_OT_add_chamber_guide,
    CAVECRAFTER_OT_add_guide,
    CAVECRAFTER_PT_chamber_guide,
    _filter_entrances_covered_by_rooms,
    _guide_collection,
    _read_cave_guides,
    _update_chamber_guide,
    _world_curve_points,
)

from .cave_operators import CAVECRAFTER_OT_generate, _reopen_cave_entrances
from .cave_panels import CAVECRAFTER_PT_panel
from .cave_properties import CAVECRAFTER_PG_settings
from .cave_registration import CLASSES, register, unregister


if __name__ == "__main__":
    register()
