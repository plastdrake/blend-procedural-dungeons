"""Shared world-space rock noise for cave passages and rooms."""

import math
from typing import Tuple


ROCK_FEATURE_SIZE = 1.0
ROCK_DISPLACEMENT_FRACTION = 0.25
MIN_ROCK_SHARPNESS = 0.25
MAX_ROCK_SHARPNESS = 4.0

_GRADIENTS = (
    (1.0, 1.0, 0.0),
    (-1.0, 1.0, 0.0),
    (1.0, -1.0, 0.0),
    (-1.0, -1.0, 0.0),
    (1.0, 0.0, 1.0),
    (-1.0, 0.0, 1.0),
    (1.0, 0.0, -1.0),
    (-1.0, 0.0, -1.0),
    (0.0, 1.0, 1.0),
    (0.0, -1.0, 1.0),
    (0.0, 1.0, -1.0),
    (0.0, -1.0, -1.0),
)


class RockNoiseField:
    def __init__(self, scale: float, seed: int, sharpness: float = 1.0):
        if scale <= 0.0:
            raise ValueError("Rock noise scale must be positive.")
        if not MIN_ROCK_SHARPNESS <= sharpness <= MAX_ROCK_SHARPNESS:
            raise ValueError(
                f"Rock sharpness must be between {MIN_ROCK_SHARPNESS} and "
                f"{MAX_ROCK_SHARPNESS}."
            )
        self.cell_size = ROCK_FEATURE_SIZE * scale
        self.seed = seed
        self.sharpness = sharpness

    @staticmethod
    def _hash(cell: Tuple[int, int, int], seed: int) -> int:
        value = (
            seed
            ^ (cell[0] * 73856093)
            ^ (cell[1] * 19349663)
            ^ (cell[2] * 83492791)
        ) & 0xFFFFFFFF
        value = ((value ^ (value >> 16)) * 0x7FEB352D) & 0xFFFFFFFF
        value = ((value ^ (value >> 15)) * 0x846CA68B) & 0xFFFFFFFF
        return value ^ (value >> 16)

    @staticmethod
    def _fade(value: float) -> float:
        return value * value * value * (
            value * (value * 6.0 - 15.0) + 10.0
        )

    @staticmethod
    def _lerp(first: float, second: float, blend: float) -> float:
        return first + (second - first) * blend

    def _gradient_noise(
        self,
        x: float,
        y: float,
        z: float,
        seed_salt: int,
    ) -> float:
        point = (x, y, z)
        cell = tuple(math.floor(coordinate) for coordinate in point)
        fraction = tuple(
            point[axis] - cell[axis] for axis in range(3)
        )
        blend = tuple(self._fade(value) for value in fraction)
        corners = [0.0] * 8
        for x_offset in (0, 1):
            for y_offset in (0, 1):
                for z_offset in (0, 1):
                    corner_cell = (
                        cell[0] + x_offset,
                        cell[1] + y_offset,
                        cell[2] + z_offset,
                    )
                    gradient_index = self._hash(
                        corner_cell,
                        self.seed ^ seed_salt,
                    ) % len(_GRADIENTS)
                    gradient = _GRADIENTS[gradient_index]
                    offset = (
                        fraction[0] - x_offset,
                        fraction[1] - y_offset,
                        fraction[2] - z_offset,
                    )
                    index = x_offset * 4 + y_offset * 2 + z_offset
                    corners[index] = sum(
                        gradient[axis] * offset[axis]
                        for axis in range(3)
                    )

        y0z0 = self._lerp(corners[0], corners[4], blend[0])
        y0z1 = self._lerp(corners[1], corners[5], blend[0])
        y1z0 = self._lerp(corners[2], corners[6], blend[0])
        y1z1 = self._lerp(corners[3], corners[7], blend[0])
        lower = self._lerp(y0z0, y0z1, blend[2])
        upper = self._lerp(y1z0, y1z1, blend[2])
        return 1.6 * self._lerp(lower, upper, blend[1])

    def sample(self, x: float, y: float, z: float) -> float:
        coordinates = tuple(
            coordinate / self.cell_size for coordinate in (x, y, z)
        )
        warp_coordinates = tuple(
            coordinates[axis]
            + 0.55
            * self._gradient_noise(
                *(coordinate / 2.0 for coordinate in coordinates),
                seed_salt,
            )
            for axis, seed_salt in enumerate(
                (0xA511E9B3, 0x63D83595, 0x1A2B3C4D)
            )
        )
        macro_coordinates = tuple(
            coordinate / 3.5 for coordinate in warp_coordinates
        )
        fine_coordinates = tuple(
            coordinate * 1.6 for coordinate in warp_coordinates
        )
        ridge_coordinates = tuple(
            coordinate * 0.8 for coordinate in warp_coordinates
        )
        macro_noise = self._gradient_noise(
            *macro_coordinates,
            0x5EEDC0DE,
        )
        medium_noise = self._gradient_noise(
            *warp_coordinates,
            0xC0FFEE,
        )
        fine_noise = self._gradient_noise(
            *fine_coordinates,
            0x9E3779B9,
        )
        ridge_source = self._gradient_noise(
            *ridge_coordinates,
            0x68BC21EB,
        )
        ridge_noise = 1.0 - 2.0 * min(1.0, abs(ridge_source))
        noise = (
            0.58 * macro_noise
            + 0.24 * medium_noise
            + 0.11 * fine_noise
            + 0.07 * ridge_noise
        )
        contrast = 0.75 + 0.5 * self.sharpness
        shaped_noise = math.tanh(noise * contrast) / math.tanh(contrast)
        return max(-0.42, min(0.9, 0.9 * shaped_noise + 0.1))
