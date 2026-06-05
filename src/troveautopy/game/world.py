from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator

from .entity import Entity, EntitySnapshot
from .offsets import TroveLayout

MAX_USER_POINTER = 0x00007FFFFFFFFFFF


@dataclass(frozen=True)
class HashListInfo:
    owner: int
    base: int
    stride: int
    count: int


@dataclass(frozen=True)
class NodeDebugSnapshot:
    bucket: int
    depth: int
    slot_address: int
    data_node_address: int
    raw_next: int
    object_address: int
    name_owner: int
    name_pointer: int
    component_vector: int
    transform_component: int
    stats_component: int
    level_component: int


class World:
    """Read-only Trove x64 entity registry traversal."""

    max_safe_bucket_count = 100_000

    def __init__(self, mem, layout: TroveLayout | None = None) -> None:
        self.mem = mem
        self.layout = layout or TroveLayout()

    def hash_list_info(self) -> HashListInfo:
        module = self.mem.module_info(self.layout.module_name)
        h = self.layout.hash_list
        owner = self.mem.read_ptr(module.base + h.owner_static_offset)
        if owner == 0:
            raise RuntimeError("Entity owner pointer is null")
        return HashListInfo(
            owner=owner,
            base=self.mem.read_ptr(owner + h.base),
            stride=self.mem.read_ptr(owner + h.stride),
            count=self.mem.read_ptr(owner + h.count),
        )

    def _first_data_node(self, slot: int) -> int:
        h = self.layout.hash_list
        raw_next = self.mem.read_ptr(slot + h.node_next)
        if raw_next & 1:
            return raw_next & h.next_mask
        return slot

    def _scan_count(self, info: HashListInfo, max_count: int | None) -> int:
        if info.count <= 0:
            return 0
        count = info.count
        if max_count is not None:
            count = min(count, max(max_count, 0))
        return min(count, self.max_safe_bucket_count)

    def _slot_address(self, info: HashListInfo, bucket: int) -> int | None:
        h = self.layout.hash_list
        if info.base < 0x10000 or info.stride <= 0:
            return None
        slot = info.base + bucket * info.stride
        if slot < info.base:
            return None
        if slot > MAX_USER_POINTER - max(h.node_next, h.node_object, 8):
            return None
        return slot

    def iter_entity_nodes(self, max_count: int | None = None, max_depth: int = 128) -> Iterator[tuple[int, int, int, int]]:
        info = self.hash_list_info()
        if info.base == 0 or info.stride == 0:
            return
        h = self.layout.hash_list
        count = self._scan_count(info, max_count)
        for bucket in range(count):
            slot = self._slot_address(info, bucket)
            if slot is None:
                break
            node = self._first_data_node(slot)
            seen: set[int] = set()
            depth = 0
            while node and node not in seen and depth < max_depth:
                seen.add(node)
                obj = self.mem.read_ptr(node + h.node_object)
                if obj:
                    yield bucket, depth, node, obj
                next_node = self.mem.read_ptr(node + h.node_next) & h.next_mask
                if next_node == node:
                    break
                node = next_node
                depth += 1

    def iter_node_debug(self, max_count: int | None = None, max_depth: int = 4) -> Iterator[NodeDebugSnapshot]:
        info = self.hash_list_info()
        h = self.layout.hash_list
        e = self.layout.entity
        count = self._scan_count(info, max_count)
        for bucket in range(count):
            slot = self._slot_address(info, bucket)
            if slot is None:
                break
            node = self._first_data_node(slot)
            seen: set[int] = set()
            depth = 0
            while node and node not in seen and depth < max_depth:
                seen.add(node)
                raw_next = self.mem.read_ptr(node + h.node_next)
                obj = self.mem.read_ptr(node + h.node_object)
                name_owner = component_vector = name_pointer = 0
                transform_component = stats_component = level_component = 0
                try:
                    name_owner = self.mem.read_ptr(obj + e.name_owner) if obj else 0
                    name_pointer = self.mem.read_ptr(name_owner) if name_owner else 0
                    component_vector = self.mem.read_ptr(obj + e.component_vector) if obj else 0
                    transform_component = self.mem.read_ptr(component_vector + e.transform_component) if component_vector else 0
                    stats_component = self.mem.read_ptr(component_vector + e.stats_component) if component_vector else 0
                    level_component = self.mem.read_ptr(component_vector + e.level_component) if component_vector else 0
                except Exception:
                    pass
                yield NodeDebugSnapshot(
                    bucket=bucket,
                    depth=depth,
                    slot_address=slot,
                    data_node_address=node,
                    raw_next=raw_next,
                    object_address=obj,
                    name_owner=name_owner,
                    name_pointer=name_pointer,
                    component_vector=component_vector,
                    transform_component=transform_component,
                    stats_component=stats_component,
                    level_component=level_component,
                )
                node = raw_next & h.next_mask
                depth += 1

    def iter_entities(self, max_count: int | None = None) -> Iterator[EntitySnapshot]:
        for bucket, depth, node, obj in self.iter_entity_nodes(max_count=max_count):
            try:
                yield Entity(self.mem, obj, self.layout.entity).snapshot(bucket, depth, node)
            except Exception:
                continue

    def list_entities(self, max_count: int | None = None, name_prefix: str | None = None) -> list[EntitySnapshot]:
        items = list(self.iter_entities(max_count=max_count))
        if name_prefix is not None:
            items = [item for item in items if item.name.startswith(name_prefix)]
        return items
