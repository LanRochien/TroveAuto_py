from __future__ import annotations

from dataclasses import dataclass, field


DEFAULT_MODULE = "Trove_x64.exe"

LOCAL_PARENT_PATTERN_LONG = (
    "48 8B 0D ?? ?? ?? ?? "
    "48 85 C9 "
    "0F 84 ?? ?? ?? ?? "
    "8B 05 ?? ?? ?? ?? "
    "39 05 ?? ?? ?? ?? "
    "74 ?? "
    "4C 8B 41 40 "
    "4D 85 C0 "
    "74 ?? "
    "49 8D 98 A0 02 00 00 "
    "49 81 C0 60 02 00 00"
)

LOCAL_PARENT_PATTERN_MEDIUM = (
    "48 8B 0D ?? ?? ?? ?? "
    "48 85 C9 "
    "0F 84 ?? ?? ?? ?? "
    "8B 05 ?? ?? ?? ?? "
    "39 05 ?? ?? ?? ?? "
    "74 ?? "
    "4C 8B 41 40"
)

HEALTH_ROOT_PATTERN_LONG = (
    "48 8B 05 ?? ?? ?? ?? "
    "C3 "
    "CC CC CC CC CC CC CC CC "
    "48 89 5C 24 08 "
    "48 89 7C 24 10 "
    "55 "
    "48 8B EC "
    "48 83"
)

HEALTH_ROOT_PATTERN_MEDIUM = (
    "48 8B 05 ?? ?? ?? ?? "
    "C3 "
    "CC CC CC CC CC CC CC CC "
    "48 89 5C 24 08"
)


@dataclass(frozen=True)
class HashListOffsets:
    owner_static_offset: int = 0x1396BC0
    base: int = 0xE0
    stride: int = 0xE8
    count: int = 0xF0
    node_next: int = 0x00
    node_object: int = 0x10
    next_mask: int = 0xFFFFFFFFFFFFFFFE


@dataclass(frozen=True)
class EntityOffsets:
    name_owner: int = 0x98
    component_vector: int = 0x130
    transform_component: int = 0x8
    stats_component: int = 0x108
    level_component: int = 0xA8
    position: int = 0xD0
    scale: int = 0x178
    health: int = 0xD8
    level: int = 0x208


@dataclass(frozen=True)
class PlayerOffsets:
    local_parent_patterns: tuple[str, ...] = (
        LOCAL_PARENT_PATTERN_LONG,
        LOCAL_PARENT_PATTERN_MEDIUM,
    )
    local_parent_pattern_rip_offset: int = 3
    local_parent_pattern_instruction_length: int = 7
    local_object: int = 0xAF0
    local_object_candidates: tuple[int, ...] = (0xAF0, 0xB70, 0xE50, 0x250)
    name: int = 0x2C8
    camera_vector: int = 0x300
    health_root_patterns: tuple[str, ...] = (
        HEALTH_ROOT_PATTERN_LONG,
        HEALTH_ROOT_PATTERN_MEDIUM,
    )
    health_root_pattern_rip_offset: int = 3
    health_root_pattern_instruction_length: int = 7
    health_root_chain_offsets: tuple[int, ...] = (0x28, 0x90, 0x130, 0xD8, 0x5F8)
    health_chains: tuple[tuple[int, ...], ...] = (
        (0x139F640, 0x20, 0x418, 0x10, 0x198),
        (0x139F470, 0x28, 0x90, 0x130, 0xD8, 0x5F8),
        (0x139F4A8, 0x28, 0x90, 0x130, 0xD8, 0x5F8),
        (0x138FE20, 0x8, 0x90, 0x130, 0xD8, 0x5F8),
    )
    max_health_delta: int = 0x8


@dataclass(frozen=True)
class TroveLayout:
    module_name: str = DEFAULT_MODULE
    hash_list: HashListOffsets = field(default_factory=HashListOffsets)
    entity: EntityOffsets = field(default_factory=EntityOffsets)
    player: PlayerOffsets = field(default_factory=PlayerOffsets)
