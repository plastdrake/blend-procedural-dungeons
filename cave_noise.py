"""Shared world-space rock noise for cave passages and rooms."""

import math
import random
from typing import Dict, Tuple


ROCK_FEATURE_SIZE = 2.5
ROCK_DISPLACEMENT_FRACTION = 0.4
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

    @staticmethod
    def _distance(
        point: Tuple[float, float, float],
        center: Tuple[float, float, float],
    ) -> float:
        return sum(
            abs(point[axis] - center[axis]) ** 1.5
            for axis in range(3)
        ) ** (1.0 / 1.5)

    def _center(self, cell: Tuple[int, int, int]) -> Tuple[float, float, float]:
        if cell not in self._centers:
            cell_seed = (
                self.seed
                ^ (cell[0] * 73856093)
                ^ (cell[1] * 19349663)
                ^ (cell[2] * 83492791)
            ) & 0xFFFFFFFF
            rng = random.Random(cell_seed)
            self._centers[cell] = tuple(
                (cell[axis] + rng.uniform(0.25, 0.75)) * self.cell_size
                for axis in range(3)
            )
        return self._centers[cell]

    def sample(self, x: float, y: float, z: float) -> float:
        cell = tuple(
            math.floor(coordinate / self.cell_size)
            for coordinate in (x, y, z)
        )
        distances = []
        for x_offset in (-1, 0, 1):
            for y_offset in (-1, 0, 1):
                for z_offset in (-1, 0, 1):
                    center = self._center(
                        (
                            cell[0] + x_offset,
                            cell[1] + y_offset,
                            cell[2] + z_offset,
                        )
                    )
                    distances.append(
                        self._distance((x, y, z), center) / self.cell_size
                    )
        distances.sort()
        core = max(0.0, 1.0 - distances[0] / 0.82) ** (
            1.65 * self.sharpness
        )
        seam = max(
            0.0,
            1.0 - (distances[1] - distances[0]) / 0.14,
        )
        seam = seam * seam * (3.0 - 2.0 * seam)
        seam **= self.sharpness
        return 0.9 * core - 0.42 * seam
