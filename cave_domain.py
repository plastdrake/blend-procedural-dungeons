"""Blender-independent value types shared by cave-generation modules."""

from typing import List, NamedTuple, Tuple


Vector3 = Tuple[float, float, float]
Face = Tuple[int, ...]


class Station(NamedTuple):
    x: float
    y: float
    z: float
    scale: float
    height_scale: float = 1.0


class CavePath(NamedTuple):
    stations: List[Station]
    openings: List[Tuple[int, int]]
    kind: str = "branch"
    closed: bool = False
    attachments: Tuple[Tuple[int, int], ...] = ()
    connections: Tuple[Tuple[int, int, int], ...] = ()
