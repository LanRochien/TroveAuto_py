from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable

from troveautopy.game.entity import EntitySnapshot, Vec3

from .geometry import AimAngles, calculate_angles, distance
from .rules import CompiledTargetRules, TargetRules, compile_rules


class EntityKind(str, Enum):
    NAMED = "named"
    BOSS = "boss"
    PLANT = "plant"
    NORMAL = "normal"
    OTHER = "other"


@dataclass(frozen=True)
class TargetSnapshot:
    entity: EntitySnapshot
    kind: EntityKind
    distance: float
    angles: AimAngles


def classify_entity(entity: EntitySnapshot, rules: TargetRules | None = None) -> EntityKind:
    active_rules = rules or TargetRules()
    name = entity.name.lower()
    if any(pattern.search(entity.name) for pattern in active_rules.compile_targets()):
        return EntityKind.NAMED
    if (entity.level is not None and entity.level >= active_rules.boss_level) or "boss" in name:
        return EntityKind.BOSS
    if "plant" in name or "harvest" in name:
        return EntityKind.PLANT
    if name.startswith("npc/"):
        return EntityKind.NORMAL
    return EntityKind.OTHER


def is_candidate(
    entity: EntitySnapshot,
    player_position: Vec3,
    compiled: CompiledTargetRules,
) -> tuple[bool, EntityKind, float]:
    rules = compiled.rules
    if not entity.name or entity.position is None:
        return False, EntityKind.OTHER, 0.0
    if entity.health is not None and entity.health <= 0:
        return False, EntityKind.OTHER, 0.0
    if any(pattern.search(entity.name) for pattern in compiled.excludes):
        return False, EntityKind.OTHER, 0.0

    dist = distance(player_position, entity.position)
    if dist > rules.max_range:
        return False, EntityKind.OTHER, dist

    kind = _classify_entity_compiled(entity, compiled)
    if kind == EntityKind.NAMED:
        return True, kind, dist
    if kind == EntityKind.BOSS:
        return rules.allow_boss, kind, dist
    if kind == EntityKind.PLANT:
        return rules.allow_plant, kind, dist
    if kind == EntityKind.NORMAL:
        return rules.allow_normal, kind, dist
    return False, kind, dist


def find_target(
    player_position: Vec3,
    entities: Iterable[EntitySnapshot],
    rules: TargetRules | None = None,
) -> TargetSnapshot | None:
    compiled = compile_rules(rules or TargetRules())
    best: TargetSnapshot | None = None
    best_score: tuple[int, float] | None = None

    for entity in entities:
        ok, kind, dist = is_candidate(entity, player_position, compiled)
        if not ok or entity.position is None:
            continue
        score = priority_score(kind, dist)
        if best_score is None or score < best_score:
            best_score = score
            best = TargetSnapshot(
                entity=entity,
                kind=kind,
                distance=dist,
                angles=calculate_angles(player_position, entity.position),
            )
    return best


def priority_score(kind: EntityKind, dist: float) -> tuple[int, float]:
    order = {
        EntityKind.NAMED: 0,
        EntityKind.PLANT: 1,
        EntityKind.BOSS: 2,
        EntityKind.NORMAL: 3,
        EntityKind.OTHER: 4,
    }
    return order[kind], dist


def _classify_entity_compiled(entity: EntitySnapshot, compiled: CompiledTargetRules) -> EntityKind:
    name = entity.name.lower()
    if any(pattern.search(entity.name) for pattern in compiled.targets):
        return EntityKind.NAMED
    if (entity.level is not None and entity.level >= compiled.rules.boss_level) or "boss" in name:
        return EntityKind.BOSS
    if "plant" in name or "harvest" in name:
        return EntityKind.PLANT
    if name.startswith("npc/"):
        return EntityKind.NORMAL
    return EntityKind.OTHER
