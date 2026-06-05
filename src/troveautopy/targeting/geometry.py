from __future__ import annotations

from dataclasses import dataclass
from math import atan2, sqrt

from troveautopy.game.entity import Vec3


@dataclass(frozen=True)
class AimAngles:
    yaw_h: float
    pitch_v: float


def distance(a: Vec3, b: Vec3) -> float:
    dx = a.x - b.x
    dy = a.y - b.y
    dz = a.z - b.z
    return sqrt(dx * dx + dy * dy + dz * dz)


def calculate_angles(origin: Vec3, target: Vec3) -> AimAngles:
    dx = target.x - origin.x
    dy = origin.y - target.y
    dz = target.z - origin.z
    horizontal = sqrt(dx * dx + dz * dz)
    return AimAngles(
        yaw_h=atan2(dx, dz),
        pitch_v=atan2(dy, horizontal),
    )

