"""Blender property groups for Cave Crafter."""

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty

from .cave_noise import MAX_ROCK_SHARPNESS, MIN_ROCK_SHARPNESS


class CAVECRAFTER_PG_settings(bpy.types.PropertyGroup):
    generation_mode: EnumProperty(
        name="Layout Mode",
        description="Generate a random cave or build one from editable guides",
        items=(
            ("RANDOM", "Procedural", "Generate a seeded random cave network"),
            ("GUIDES", "Guide Based", "Use Cave Crafter curve and chamber guides"),
        ),
        default="RANDOM",
    )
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
        description="Legacy fallback scale for chamber dimensions",
        default=2.2,
        min=1.2,
        max=4.0,
    )
    chamber_width_min: FloatProperty(
        name="Minimum Chamber Width",
        description="Smallest random width multiplier for chambers",
        default=1.5,
        min=1.1,
        max=4.0,
    )
    chamber_width_max: FloatProperty(
        name="Maximum Chamber Width",
        description="Largest random width multiplier for chambers",
        default=2.5,
        min=1.1,
        max=4.0,
    )
    chamber_height_min: FloatProperty(
        name="Minimum Chamber Height",
        description="Smallest random height multiplier for chambers",
        default=1.25,
        min=1.1,
        max=3.0,
    )
    chamber_height_max: FloatProperty(
        name="Maximum Chamber Height",
        description="Largest random height multiplier for chambers",
        default=1.8,
        min=1.1,
        max=3.0,
    )
    chamber_length: FloatProperty(
        name="Chamber Length",
        description="How far each chamber blends into the adjoining passage",
        default=2.2,
        min=0.5,
        max=5.0,
    )
    side_passage_count: IntProperty(
        name="Side Passages",
        description="Number of branches connected to the main passage",
        default=2,
        min=0,
        max=12,
    )
    branch_length: IntProperty(
        name="Branch Length",
        description="Length of each side passage in route sections",
        default=4,
        min=2,
        max=12,
    )
    loop_count: IntProperty(
        name="Loops",
        description="Number of alternate routes reconnecting to the main passage",
        default=1,
        min=0,
        max=6,
    )
    closed_main_loop: BoolProperty(
        name="Close Main Route",
        description="Join the ends of the main passage into one large loop",
        default=False,
    )
    vertical_relief: FloatProperty(
        name="Vertical Relief",
        description="Maximum height variation above or below the starting level",
        default=6.0,
        min=0.0,
        max=30.0,
        subtype="DISTANCE",
    )
    max_slope: FloatProperty(
        name="Maximum Slope",
        description="Steepest walkable floor grade in degrees",
        default=12.0,
        min=0.0,
        max=35.0,
    )
    roughness: FloatProperty(
        name="Rockiness",
        description="Strength of rock-like relief on cave walls, ceilings, and junctions",
        default=0.75,
        min=0.0,
        max=1.0,
    )
    rock_noise_scale: FloatProperty(
        name="Rock Noise Scale",
        description=(
            "World-space rock feature scale shared by tunnel walls and room "
            "walls; matching values create matching feature sizes"
        ),
        default=1.0,
        min=0.5,
        max=3.0,
    )
    rock_sharpness: FloatProperty(
        name="Rockiness Sharpness",
        description=(
            "Lower values round the rock relief; higher values make peaks "
            "and seams crisper"
        ),
        default=1.0,
        min=MIN_ROCK_SHARPNESS,
        max=MAX_ROCK_SHARPNESS,
    )
    corridor_distortion: FloatProperty(
        name="Corridor Distortion",
        description=(
            "Adds outward-only organic bulges to corridors; values above one "
            "create stronger protrusions, and zero keeps the profile even"
        ),
        default=0.35,
        min=0.0,
        max=2.0,
    )
    corridor_distortion_scale: FloatProperty(
        name="Distortion Scale",
        description=(
            "Approximate world-space size of broad corridor bulges, "
            "independent of their amount"
        ),
        default=6.0,
        min=1.0,
        max=20.0,
        subtype="DISTANCE",
    )
    merge_resolution: FloatProperty(
        name="Mesh Resolution",
        description=(
            "Controls final mesh density during the cave merge; smaller "
            "values create more polygons, larger values create fewer"
        ),
        default=0.25,
        min=0.1,
        max=0.75,
        subtype="DISTANCE",
    )
    floor_roughness: FloatProperty(
        name="Floor Unevenness",
        description="Amount of shallow, walkable variation across cave floors",
        default=0.35,
        min=0.0,
        max=1.0,
    )
