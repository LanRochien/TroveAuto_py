from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
import string

from .offsets import EntityOffsets


@dataclass(frozen=True)
class Vec3:
    x: float
    y: float
    z: float

    def is_reasonable(self) -> bool:
        return all(isfinite(v) and abs(v) < 1_000_000 for v in (self.x, self.y, self.z))


@dataclass
class EntitySnapshot:
    bucket: int
    depth: int
    node_address: int
    object_address: int
    name: str
    position: Vec3 | None
    scale: float | None
    health: float | None
    level: int | None


class Entity:
    def __init__(self, mem, object_address: int, offsets: EntityOffsets | None = None) -> None:
        self.mem = mem
        self.object_address = object_address
        self.offsets = offsets or EntityOffsets()

    def _component_vector(self) -> int:
        return self.mem.read_ptr(self.object_address + self.offsets.component_vector)

    def _component(self, component_offset: int) -> int:
        vector = self._component_vector()
        if vector == 0:
            return 0
        return self.mem.read_ptr(vector + component_offset)

    def read_name(self, max_len: int = 160) -> str:
        name_owner = self.mem.read_ptr(self.object_address + self.offsets.name_owner)
        if name_owner == 0:
            return ""
        direct = self.mem.read_c_string(name_owner, max_len=max_len)
        if _looks_like_object_name(direct):
            return direct
        name_ptr = self.mem.read_ptr(name_owner)
        if name_ptr == 0:
            return direct if _looks_printable(direct) else ""
        indirect = self.mem.read_c_string(name_ptr, max_len=max_len)
        if _looks_like_object_name(indirect) or _looks_printable(indirect):
            return indirect
        return direct if _looks_printable(direct) else ""

    def read_position(self) -> Vec3 | None:
        transform = self._component(self.offsets.transform_component)
        if transform == 0:
            return None
        base = transform + self.offsets.position
        value = Vec3(
            self.mem.read_float(base),
            self.mem.read_float(base + 4),
            self.mem.read_float(base + 8),
        )
        return value if value.is_reasonable() else None

    def read_scale(self) -> float | None:
        transform = self._component(self.offsets.transform_component)
        if transform == 0:
            return None
        value = self.mem.read_float(transform + self.offsets.scale)
        return value if isfinite(value) and 0 <= value < 10_000 else None

    def read_health(self) -> float | None:
        stats = self._component(self.offsets.stats_component)
        if stats == 0:
            return None
        value = self.mem.read_double(stats + self.offsets.health)
        return value if isfinite(value) and 0 <= value < 1e18 else None

    def read_level_candidate(self) -> int | None:
        level_component = self._component(self.offsets.level_component)
        if level_component == 0:
            return None
        value = self.mem.read_u32(level_component + self.offsets.level)
        return value if value < 10_000 else None

    def snapshot(self, bucket: int, depth: int, node_address: int) -> EntitySnapshot:
        return EntitySnapshot(
            bucket=bucket,
            depth=depth,
            node_address=node_address,
            object_address=self.object_address,
            name=self.read_name(),
            position=self.read_position(),
            scale=self.read_scale(),
            health=self.read_health(),
            level=self.read_level_candidate(),
        )


def _looks_printable(value: str) -> bool:
    if not value:
        return False
    allowed = set(string.printable)
    printable = sum(1 for char in value if char in allowed and char not in "\r\n\t\x0b\x0c")
    return printable / max(len(value), 1) >= 0.85


def _looks_like_object_name(value: str) -> bool:
    prefixes = (
        "npc/",
        "portal",
        "placeable/",
        "abilities/",
        "services/",
        "harvest",
        "client/",
        "kiwi/",
        "custom_",
        "collect",
    )
    return _looks_printable(value) and value.startswith(prefixes)
