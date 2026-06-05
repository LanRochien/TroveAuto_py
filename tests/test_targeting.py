from __future__ import annotations

from math import pi
import unittest

from troveautopy.game.scanner import GameScanner
from troveautopy.targeting.finder import EntityKind, find_target
from troveautopy.targeting.geometry import calculate_angles, distance
from troveautopy.targeting.rules import TargetRules
from tests.fakes import SparseMemory


def write_local_parent_pattern(mem: SparseMemory, instruction: int, target: int) -> None:
    disp = target - (instruction + 7)
    mem.write_bytes(
        instruction,
        bytes.fromhex("48 8B 0D")
        + disp.to_bytes(4, "little", signed=True)
        + bytes.fromhex(
            "48 85 C9 "
            "0F 84 8D 00 00 00 "
            "8B 05 21 2B E6 00 "
            "39 05 E7 1E E8 00 "
            "74 7F "
            "4C 8B 41 40 "
            "4D 85 C0 "
            "74 76 "
            "49 8D 98 A0 02 00 00 "
            "49 81 C0 60 02 00 00"
        ),
    )


def write_object(
    mem: SparseMemory,
    obj: int,
    name: str,
    x: float,
    y: float,
    z: float,
    health: float,
    scale: float,
    level: int,
) -> None:
    component_vector = obj + 0x2000
    transform = obj + 0x3000
    stats = obj + 0x4000
    level_component = obj + 0x5000

    if name:
        name_owner = obj + 0x1000
        name_text = obj + 0x1100
        mem.write_u64(obj + 0x98, name_owner)
        mem.write_u64(name_owner, name_text)
        mem.write_c_string(name_text, name)
    else:
        mem.write_u64(obj + 0x98, 0)

    mem.write_u64(obj + 0x130, component_vector)
    mem.write_u64(component_vector + 0x8, transform)
    mem.write_u64(component_vector + 0x108, stats)
    mem.write_u64(component_vector + 0xA8, level_component)

    mem.write_float(transform + 0xD0, x)
    mem.write_float(transform + 0xD4, y)
    mem.write_float(transform + 0xD8, z)
    mem.write_float(transform + 0x178, scale)
    mem.write_double(stats + 0xD8, health)
    mem.write_u32(level_component + 0x208, level)


def build_scan_memory() -> SparseMemory:
    mem = SparseMemory(module_base=0x10000000, module_size=0x4000)
    owner = 0x20000000
    base = 0x30000000
    stride = 0x20
    count = 4
    local_parent = 0x70000000
    local_parent_slot = mem.module.base + 0x3000
    player_obj = 0x60000000
    normal_obj = 0x61000000
    boss_obj = 0x62000000
    plant_obj = 0x63000000

    mem.write_u64(mem.module.base + 0x1396BC0, owner)
    write_local_parent_pattern(mem, mem.module.base + 0x1000, local_parent_slot)
    mem.write_u64(local_parent_slot, local_parent)
    mem.write_u64(local_parent + 0x250, player_obj)
    mem.write_u64(owner + 0xE0, base)
    mem.write_u64(owner + 0xE8, stride)
    mem.write_u64(owner + 0xF0, count)

    for index, obj in enumerate((player_obj, normal_obj, boss_obj, plant_obj)):
        bucket = base + index * stride
        mem.write_u64(bucket + 0x00, 0)
        mem.write_u64(bucket + 0x10, obj)

    write_object(mem, player_obj, "", 0.0, 0.0, 0.0, 0.0, 0.5, 0)
    mem.write_float(player_obj + 0x300, 1.0)
    mem.write_float(player_obj + 0x304, 0.0)
    mem.write_float(player_obj + 0x308, 0.0)

    write_object(mem, normal_obj, "npc/biped_crabwarrior", 10.0, 0.0, 0.0, 100.0, 0.65, 2)
    write_object(mem, boss_obj, "npc/boss_shadow", 50.0, 0.0, 0.0, 1000.0, 0.9, 7)
    write_object(mem, plant_obj, "harvest/sunlight_bulb", 4.0, 0.0, 0.0, 1.0, 1.0, 0)
    return mem


class TargetingTests(unittest.TestCase):
    def test_distance_and_angles_match_legacy_formula(self) -> None:
        mem = build_scan_memory()
        snapshot = GameScanner(mem).scan(max_count=4)
        player_pos = snapshot.player.position
        self.assertIsNotNone(player_pos)
        assert player_pos is not None

        target = next(entity for entity in snapshot.entities if entity.name == "npc/biped_crabwarrior")
        self.assertIsNotNone(target.position)
        assert target.position is not None

        self.assertAlmostEqual(distance(player_pos, target.position), 10.0)
        angles = calculate_angles(player_pos, target.position)
        self.assertAlmostEqual(angles.yaw_h, pi / 2)
        self.assertAlmostEqual(angles.pitch_v, 0.0)

    def test_scanner_finds_priority_target_without_writing_memory(self) -> None:
        snapshot = GameScanner(build_scan_memory()).scan(max_count=4)

        self.assertEqual(snapshot.player.source, "global")
        self.assertIsNotNone(snapshot.target)
        assert snapshot.target is not None
        self.assertEqual(snapshot.target.kind, EntityKind.PLANT)
        self.assertEqual(snapshot.target.entity.name, "harvest/sunlight_bulb")
        self.assertAlmostEqual(snapshot.target.distance, 4.0)

    def test_explicit_target_pattern_wins_before_fallback_kinds(self) -> None:
        snapshot = GameScanner(build_scan_memory()).scan(
            max_count=4,
            rules=TargetRules(target_patterns=(r"crabwarrior",)),
        )

        self.assertIsNotNone(snapshot.target)
        assert snapshot.target is not None
        self.assertEqual(snapshot.target.kind, EntityKind.NAMED)
        self.assertEqual(snapshot.target.entity.name, "npc/biped_crabwarrior")

    def test_excludes_and_disabled_kinds_are_honored(self) -> None:
        snapshot = GameScanner(build_scan_memory()).scan(
            max_count=4,
            rules=TargetRules(
                exclude_patterns=(r"boss", r"harvest"),
                allow_normal=True,
                allow_boss=True,
                allow_plant=True,
            ),
        )

        self.assertIsNotNone(snapshot.target)
        assert snapshot.target is not None
        self.assertEqual(snapshot.target.kind, EntityKind.NORMAL)
        self.assertEqual(snapshot.target.entity.name, "npc/biped_crabwarrior")

    def test_find_target_returns_none_without_player_position_candidates(self) -> None:
        snapshot = GameScanner(build_scan_memory()).scan(max_count=4)
        self.assertIsNotNone(snapshot.player.position)
        target = find_target(
            snapshot.player.position,
            snapshot.entities,
            rules=TargetRules(max_range=1.0),
        )

        self.assertIsNone(target)


if __name__ == "__main__":
    unittest.main()
