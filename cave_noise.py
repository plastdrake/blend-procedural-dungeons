"""Shared world-space rock noise for cave passages and rooms."""

import math
import random
from typing import Dict, Tuple


ROCK_FEATURE_SIZE = 1.0
ROCK_DISPLACEMENT_FRACTION = 0.6
MIN_ROCK_SHARPNESS = 0.5
MAX_ROCK_SHARPNESS = 2.0


class RockNoiseField:
    def __init__(self, scale: float, seed: int, sharpness: float = 1.0):
        if scale <= 0.0:
            raise ValueError("Rock noise scale must be positive.")
        if not MIN_ROCK_SHARPNESS <= sharpness <= MAX_ROCK_SHARPNESS:
            raise ValueError(
                "Rock sharpness must be between 0.5 and 2.0."
            )
        self.cell_size = ROCK_FEATURE_SIZE * scale
        self.seed = seed
        self.sharpness = sharpness
        self._centers: Dict[Tuple[int, int, int], Tuple[float, float, float]] = {}

    def _center(
        self,
        cell: Tuple[int, int, int],
    ) -> Tuple[float, float, float]:
        if cell not in self._centers:
            cell_seed = (
                self.seed
                ^ (cell[0] * 73856093)
                ^ (cell[1] * 19349663)
                ^ (cell[2] * 83492791)
            ) & 0xFFFFFFFF
            rng = random.Random(cell_seed)
            self._centers[cell] = tuple(
                (cell[axis] + rng.uniform(0.1, 0.9)) * self.cell_size
                for axis in range(3)
            )
        return self._centers[cell]

    @staticmethod
    def _smoothstep(edge0: float, edge1: float, value: float) -> float:
        blend = max(0.0, min(1.0, (value - edge0) / (edge1 - edge0)))
        return blend * blend * (3.0 - 2.0 * blend)

    def _sample_component(
        self,
        x: float,
        y: float,
        z: float,
        face_start: float,
        face_end: float,
        seam_width: float,
    ) -> float:
        point = (x, y, z)
        cell = tuple(
            math.floor(coordinate / self.cell_size)
            for coordinate in point
        )
        distances = []
        for x_offset in (-1, 0, 1):
            for y_offset in (-1, 0, 1):
                for z_offset in (-1, 0, 1):
                    neighbor_cell = (
                        cell[0] + x_offset,
                        cell[1] + y_offset,
                        cell[2] + z_offset,
                    )
                    center = self._center(neighbor_cell)
                    distances.append(
                        (
                            math.dist(point, center) / self.cell_size,
                            neighbor_cell,
                            center,
                        )
                    )
        distances.sort(key=lambda candidate: candidate[0])
        _, nearest_cell, nearest_center = distances[0]
        cell_interior = distances[1][0] - distances[0][0]
        face_blend = self._smoothstep(
            face_start,
            face_end,
            cell_interior,
        )
        face_blend **= self.sharpness
        face_height = 0.25 + 0.4 * (
            self._hash_value(nearest_cell, self.seed ^ 0xA511E9B3) + 1.0
        ) * 0.5
        face_tilt = sum(
            (point[axis] - nearest_center[axis])
            / self.cell_size
            * 0.32
            * self._hash_value(
                nearest_cell,
                self.seed ^ (0x63D83595 + axis * 0x9E3779B9),
            )
            for axis in range(3)
        )
        face_height = max(0.15, min(0.8, face_height + face_tilt))
        fracture_depth = 0.42 * (
            1.0
            - self._smoothstep(
                0.0,
                seam_width,
                cell_interior,
            )
        )
        return face_height * face_blend - fracture_depth

    @staticmethod
    def _hash_value(cell: Tuple[int, int, int], seed: int) -> float:
        value = (
            seed
            ^ (cell[0] * 73856093)
            ^ (cell[1] * 19349663)
            ^ (cell[2] * 83492791)
        ) & 0xFFFFFFFF
        value = ((value ^ (value >> 16)) * 0x7FEB352D) & 0xFFFFFFFF
        value = ((value ^ (value >> 15)) * 0x846CA68B) & 0xFFFFFFFF
        value ^= value >> 16
        return 2.0 * value / 0xFFFFFFFF - 1.0

    def _detail_noise(self, x: float, y: float, z: float) -> float:
        detail_size = self.cell_size * 0.42
        coordinates = tuple(
            coordinate / detail_size for coordinate in (x, y, z)
        )
        cell = tuple(math.floor(coordinate) for coordinate in coordinates)
        blend = tuple(
            coordinates[axis] - cell[axis] for axis in range(3)
        )
        corners = [
            [
                self._hash_value(
                    (
                        cell[0] + x_offset,
                        cell[1] + y_offset,
                        cell[2] + z_offset,
                    ),
                    self.seed ^ 0x9E3779B9,
                )
                for z_offset in (0, 1)
            ]
            for x_offset in (0, 1)
            for y_offset in (0, 1)
        ]
        x_values = []
        for x_index in range(2):
            y_values = []
            for y_index in range(2):
                y_values.append(
                    corners[x_index * 2 + y_index][0] * (1.0 - blend[2])
                    + corners[x_index * 2 + y_index][1] * blend[2]
                )
            x_values.append(
                y_values[0] * (1.0 - blend[1]) + y_values[1] * blend[1]
            )
        return x_values[0] * (1.0 - blend[0]) + x_values[1] * blend[0]

    def sample(self, x: float, y: float, z: float) -> float:
        broad_rocks = self._sample_component(
            x,
            y,
            z,
            0.08,
            0.2,
            0.09,
        )
        chipped_detail = 0.22 * self._detail_noise(x, y, z)
        return max(-0.42, min(0.9, broad_rocks + chipped_detail))
