from __future__ import annotations

from dataclasses import dataclass
from math import sqrt

from .entity import Entity, Vec3
from .offsets import TroveLayout
from .world import World


@dataclass(frozen=True)
class PlayerSnapshot:
    object_address: int = 0
    node_address: int = 0
    bucket: int = -1
    depth: int = -1
    source: str = ""
    local_parent_address: int = 0
    local_object_pointer_address: int = 0
    name: str = ""
    position: Vec3 | None = None
    health: float | None = None
    max_health: float | None = None
    health_address: int = 0
    camera: Vec3 | None = None
    camera_length: float | None = None
    scale: float | None = None


class Player:
    """Read-only player discovery.

    The x64 path is the local-player global parent:
    [module + 0x139F870] -> parent, then one of the known child offsets under
    that parent points to the player object. Hash list traversal is not used as
    a fallback for local-player discovery because unnamed entity-like objects
    can produce false positives.
    """

    min_camera_length = 0.9
    max_camera_length = 1.1
    expected_scale = 0.5
    scale_tolerance = 0.15

    def __init__(self, mem, layout: TroveLayout | None = None) -> None:
        self.mem = mem
        self.layout = layout or TroveLayout()

    def read_camera(self, object_address: int) -> tuple[Vec3, float] | None:
        base = object_address + self.layout.player.camera_vector
        camera = Vec3(
            self.mem.read_float(base),
            self.mem.read_float(base + 4),
            self.mem.read_float(base + 8),
        )
        if not camera.is_reasonable():
            return None
        length = sqrt(camera.x * camera.x + camera.y * camera.y + camera.z * camera.z)
        if not self.min_camera_length <= length <= self.max_camera_length:
            return None
        return camera, length

    def read_name(self, object_address: int, max_len: int = 64) -> str:
        name_ptr = self.mem.read_ptr(object_address + self.layout.player.name)
        if name_ptr == 0:
            return ""
        name = self.mem.read_c_string(name_ptr, max_len=max_len)
        return name if _looks_like_player_name(name) else ""

    def read_health_info(self) -> tuple[float | None, float | None, int]:
        try:
            address = self._resolve_pattern_health_address()
            if address:
                current = self.mem.read_u64(address)
                maximum = self.mem.read_u64(address + self.layout.player.max_health_delta)
                if _looks_like_health(current, maximum):
                    return float(current), float(maximum), address
        except Exception:
            pass

        module = self.mem.module_info(self.layout.module_name)
        for offsets in self.layout.player.health_chains:
            try:
                address = self.mem.resolve_ptr_chain(module.base, list(offsets))
                if address == 0:
                    continue
                current = self.mem.read_u64(address)
                maximum = self.mem.read_u64(address + self.layout.player.max_health_delta)
            except Exception:
                continue
            if _looks_like_health(current, maximum):
                return float(current), float(maximum), address
        return None, None, 0

    def health_root_static_address(self) -> int:
        errors: list[str] = []
        for pattern in self.layout.player.health_root_patterns:
            hits = self.mem.aob_scan_module(self.layout.module_name, pattern)
            if len(hits) == 1:
                instruction = hits[0]
                disp = self.mem.read_i32(instruction + self.layout.player.health_root_pattern_rip_offset)
                return instruction + self.layout.player.health_root_pattern_instruction_length + disp
            errors.append(f"{len(hits)} hits for {pattern!r}")
        raise RuntimeError("Could not resolve local player health root from patterns: " + "; ".join(errors))

    def _resolve_pattern_health_address(self) -> int:
        return _resolve_ptr_chain_from_address(
            self.mem,
            self.health_root_static_address(),
            self.layout.player.health_root_chain_offsets,
        )

    def _is_unnamed(self, object_address: int) -> bool:
        return self.mem.read_ptr(object_address + self.layout.entity.name_owner) == 0

    def _is_player_like(self, snapshot: PlayerSnapshot) -> bool:
        if snapshot.position is None or snapshot.camera is None:
            return False
        if snapshot.scale is None:
            return False
        return abs(snapshot.scale - self.expected_scale) <= self.scale_tolerance

    def local_object_address(self) -> int:
        address, _parent, _slot = self.local_object_address_info()
        return address

    def local_parent_static_address(self) -> int:
        errors: list[str] = []
        for pattern in self.layout.player.local_parent_patterns:
            hits = self.mem.aob_scan_module(self.layout.module_name, pattern)
            if len(hits) == 1:
                instruction = hits[0]
                disp = self.mem.read_i32(instruction + self.layout.player.local_parent_pattern_rip_offset)
                return instruction + self.layout.player.local_parent_pattern_instruction_length + disp
            errors.append(f"{len(hits)} hits for {pattern!r}")
        raise RuntimeError("Could not resolve local player global entry from patterns: " + "; ".join(errors))

    def local_parent_static_offset(self) -> int:
        module = self.mem.module_info(self.layout.module_name)
        return self.local_parent_static_address() - module.base

    def local_object_address_info(self) -> tuple[int, int, int]:
        for address, parent, slot in self.iter_local_object_address_info():
            return address, parent, slot
        return 0, 0, 0

    def iter_local_object_address_info(self) -> list[tuple[int, int, int]]:
        parent = self.mem.read_ptr(self.local_parent_static_address())
        if parent == 0:
            return []
        offsets = self.layout.player.local_object_candidates
        if not offsets:
            offsets = (self.layout.player.local_object,)
        items: list[tuple[int, int, int]] = []
        seen: set[int] = set()
        for offset in offsets:
            if offset in seen:
                continue
            seen.add(offset)
            slot = parent + offset
            items.append((self.mem.read_ptr(slot), parent, slot))
        return items

    def snapshot_from_object(
        self,
        bucket: int,
        depth: int,
        node_address: int,
        object_address: int,
        source: str = "",
        local_parent_address: int = 0,
        local_object_pointer_address: int = 0,
    ) -> PlayerSnapshot | None:
        if not self._is_unnamed(object_address):
            return None

        entity = Entity(self.mem, object_address, self.layout.entity)
        name = self.read_name(object_address)
        position = entity.read_position()
        health, max_health, health_address = self.read_health_info()
        scale = entity.read_scale()
        camera_info = self.read_camera(object_address)
        if camera_info is None:
            return None
        camera, camera_length = camera_info

        snapshot = PlayerSnapshot(
            object_address=object_address,
            node_address=node_address,
            bucket=bucket,
            depth=depth,
            source=source,
            local_parent_address=local_parent_address,
            local_object_pointer_address=local_object_pointer_address,
            name=name,
            position=position,
            health=health,
            max_health=max_health,
            health_address=health_address,
            camera=camera,
            camera_length=camera_length,
            scale=scale,
        )
        return snapshot if self._is_player_like(snapshot) else None

    def _find_node_for_object(self, target_object_address: int, max_count: int | None = None) -> tuple[int, int, int] | None:
        world = World(self.mem, self.layout)
        for bucket, depth, node_address, object_address in world.iter_entity_nodes(max_count=max_count):
            if object_address == target_object_address:
                return bucket, depth, node_address
        return None

    def discover_global(self, max_count: int | None = None) -> PlayerSnapshot | None:
        candidates = self.iter_local_object_address_info()
        for object_address, parent, slot in candidates:
            if object_address == 0:
                continue
            try:
                node_info = self._find_node_for_object(object_address, max_count=max_count)
            except Exception:
                node_info = None
            bucket, depth, node_address = node_info if node_info is not None else (-1, -1, 0)
            try:
                snapshot = self.snapshot_from_object(
                    bucket,
                    depth,
                    node_address,
                    object_address,
                    source="global",
                    local_parent_address=parent,
                    local_object_pointer_address=slot,
                )
            except Exception:
                snapshot = None
            if snapshot is not None:
                return snapshot
        return None

    def discover_hash_list(self, max_count: int | None = None) -> PlayerSnapshot | None:
        world = World(self.mem, self.layout)
        for bucket, depth, node_address, object_address in world.iter_entity_nodes(max_count=max_count):
            try:
                snapshot = self.snapshot_from_object(
                    bucket,
                    depth,
                    node_address,
                    object_address,
                    source="hash_list",
                )
            except Exception:
                continue
            if snapshot is not None:
                return snapshot
        return None

    def discover(self, max_count: int | None = None) -> PlayerSnapshot | None:
        return self.discover_global(max_count=max_count)

    def snapshot(self, max_count: int | None = None) -> PlayerSnapshot:
        return self.discover(max_count=max_count) or PlayerSnapshot()


def _looks_like_player_name(value: str) -> bool:
    if not value or len(value) > 32:
        return False
    allowed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-[]")
    return all(char in allowed for char in value) and any(char.isalpha() for char in value)


def _looks_like_health(current: int, maximum: int) -> bool:
    return 0 <= current <= maximum <= 100_000_000_000


def _resolve_ptr_chain_from_address(mem, address: int, offsets: tuple[int, ...]) -> int:
    for offset in offsets:
        address = mem.read_ptr(address)
        if address == 0:
            return 0
        address += offset
    return address
