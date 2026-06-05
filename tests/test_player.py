from __future__ import annotations

import unittest

from troveautopy.game.offsets import (
    HEALTH_ROOT_PATTERN_LONG,
    LOCAL_PARENT_PATTERN_LONG,
    LOCAL_PARENT_PATTERN_MEDIUM,
)
from troveautopy.game.player import Player
from tests.fakes import SparseMemory


class PlayerTests(unittest.TestCase):
    def build_memory(self) -> SparseMemory:
        mem = SparseMemory(module_base=0x10000000, module_size=0x4000)
        owner = 0x20000000
        base = 0x30000000
        stride = 0x18
        count = 2
        linked_node = 0x30000100
        npc_obj = 0x50000000
        player_obj = 0x60000000
        local_parent = 0x70000000
        local_parent_slot = mem.module.base + 0x3000

        mem.write_u64(mem.module.base + 0x1396BC0, owner)
        self.write_local_parent_pattern(mem, LOCAL_PARENT_PATTERN_LONG, mem.module.base + 0x1000, local_parent_slot)
        mem.write_u64(local_parent_slot, local_parent)
        mem.write_u64(local_parent + 0x250, player_obj)
        mem.write_u64(owner + 0xE0, base)
        mem.write_u64(owner + 0xE8, stride)
        mem.write_u64(owner + 0xF0, count)

        bucket0 = base
        mem.write_u64(bucket0 + 0x00, 0)
        mem.write_u64(bucket0 + 0x10, npc_obj)

        bucket1 = base + stride
        mem.write_u64(bucket1 + 0x00, linked_node | 1)
        mem.write_u64(bucket1 + 0x10, 0)
        mem.write_u64(linked_node + 0x00, 0)
        mem.write_u64(linked_node + 0x10, player_obj)

        self.write_named_object(mem, npc_obj)
        self.write_player_object(mem, player_obj)
        self.write_player_health_chain(mem, current=1_199_332, maximum=2_318_786)
        return mem

    def write_local_parent_pattern(self, mem: SparseMemory, pattern: str, instruction: int, target: int) -> None:
        disp = target - (instruction + 7)
        if pattern == LOCAL_PARENT_PATTERN_LONG:
            tail = (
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
            )
        elif pattern == LOCAL_PARENT_PATTERN_MEDIUM:
            tail = (
                "48 85 C9 "
                "0F 84 8D 00 00 00 "
                "8B 05 21 2B E6 00 "
                "39 05 E7 1E E8 00 "
                "74 7F "
                "4C 8B 41 40"
            )
        else:
            raise ValueError("unsupported test pattern")
        mem.write_bytes(
            instruction,
            bytes.fromhex("48 8B 0D")
            + disp.to_bytes(4, "little", signed=True)
            + bytes.fromhex(tail),
        )

    def write_named_object(self, mem: SparseMemory, obj: int) -> None:
        name_owner = obj + 0x1000
        name_text = obj + 0x1100
        component_vector = obj + 0x2000
        transform = obj + 0x3000

        mem.write_u64(obj + 0x98, name_owner)
        mem.write_u64(name_owner, name_text)
        mem.write_c_string(name_text, "npc/biped_crabwarrior")
        mem.write_u64(obj + 0x130, component_vector)
        mem.write_u64(component_vector + 0x8, transform)
        mem.write_float(transform + 0xD0, 1.0)
        mem.write_float(transform + 0xD4, 2.0)
        mem.write_float(transform + 0xD8, 3.0)
        mem.write_float(transform + 0x178, 0.65)
        mem.write_float(obj + 0x300, 1.0)
        mem.write_float(obj + 0x304, 0.0)
        mem.write_float(obj + 0x308, 0.0)

    def write_player_object(self, mem: SparseMemory, obj: int) -> None:
        component_vector = obj + 0x2000
        transform = obj + 0x3000
        name_text = obj + 0x6000

        mem.write_u64(obj + 0x98, 0)
        mem.write_u64(obj + 0x130, component_vector)
        mem.write_u64(obj + 0x2C8, name_text)
        mem.write_c_string(name_text, "_Vik_")
        mem.write_u64(component_vector + 0x8, transform)
        mem.write_float(transform + 0xD0, -789.537)
        mem.write_float(transform + 0xD4, 154.001)
        mem.write_float(transform + 0xD8, -1559.651)
        mem.write_float(transform + 0x178, 0.5)
        mem.write_float(obj + 0x300, -0.571192)
        mem.write_float(obj + 0x304, -0.213134)
        mem.write_float(obj + 0x308, -0.792662)

    def write_player_health_chain(self, mem: SparseMemory, current: int, maximum: int) -> None:
        health_root_slot = mem.module.base + 0x3400
        first = 0x71000000
        second = 0x72000000
        third = 0x73000000
        health_base = 0x74000000
        health_address = health_base + 0x198

        self.write_health_root_pattern(mem, HEALTH_ROOT_PATTERN_LONG, mem.module.base + 0x1800, health_root_slot)
        mem.write_u64(health_root_slot, first)
        mem.write_u64(mem.module.base + 0x139F640, first)
        mem.write_u64(first + 0x20, second)
        mem.write_u64(second + 0x418, third)
        mem.write_u64(third + 0x10, health_base)
        mem.write_u64(health_address, current)
        mem.write_u64(health_address + 0x8, maximum)

    def write_health_root_pattern(self, mem: SparseMemory, pattern: str, instruction: int, target: int) -> None:
        disp = target - (instruction + 7)
        if pattern != HEALTH_ROOT_PATTERN_LONG:
            raise ValueError("unsupported test pattern")
        mem.write_bytes(
            instruction,
            bytes.fromhex(
                "48 8B 05"
            )
            + disp.to_bytes(4, "little", signed=True)
            + bytes.fromhex(
                "C3 "
                "CC CC CC CC CC CC CC CC "
                "48 89 5C 24 08 "
                "48 89 7C 24 10 "
                "55 "
                "48 8B EC "
                "48 83"
            ),
        )

    def test_discover_global_player_pointer(self) -> None:
        snapshot = Player(self.build_memory()).discover(max_count=2)

        self.assertIsNotNone(snapshot)
        assert snapshot is not None
        self.assertEqual(snapshot.object_address, 0x60000000)
        self.assertEqual(snapshot.node_address, 0x30000100)
        self.assertEqual((snapshot.bucket, snapshot.depth), (1, 0))
        self.assertEqual(snapshot.source, "global")
        self.assertEqual(snapshot.name, "_Vik_")
        self.assertAlmostEqual(snapshot.position.x, -789.537, places=3)
        self.assertAlmostEqual(snapshot.position.y, 154.001, places=3)
        self.assertAlmostEqual(snapshot.position.z, -1559.651, places=3)
        self.assertEqual(snapshot.health, 1_199_332)
        self.assertEqual(snapshot.max_health, 2_318_786)
        self.assertEqual(snapshot.health_address, 0x74000198)
        self.assertAlmostEqual(snapshot.scale, 0.5, places=3)
        self.assertAlmostEqual(snapshot.camera_length, 1.0, places=5)

    def test_health_root_resolves_from_pattern(self) -> None:
        mem = self.build_memory()
        player = Player(mem)

        self.assertEqual(player.health_root_static_address(), mem.module.base + 0x3400)
        self.assertEqual(player.read_health_info(), (1_199_332.0, 2_318_786.0, 0x74000198))

    def test_discover_uses_global_player_pointer_even_with_hash_decoy(self) -> None:
        mem = self.build_memory()
        decoy_obj = 0x61000000
        bucket0 = 0x30000000
        mem.write_u64(bucket0 + 0x10, decoy_obj)
        self.write_player_object(mem, decoy_obj)
        mem.write_float(decoy_obj + 0x3000 + 0xD0, 111.0)

        snapshot = Player(mem).discover(max_count=2)

        self.assertIsNotNone(snapshot)
        assert snapshot is not None
        self.assertEqual(snapshot.object_address, 0x60000000)
        self.assertEqual(snapshot.node_address, 0x30000100)

    def test_discover_accepts_current_global_child_offset(self) -> None:
        mem = self.build_memory()
        local_parent = 0x70000000
        mem.write_u64(local_parent + 0x250, 0)
        mem.write_u64(local_parent + 0xAF0, 0x60000000)

        snapshot = Player(mem).discover(max_count=2)

        self.assertIsNotNone(snapshot)
        assert snapshot is not None
        self.assertEqual(snapshot.object_address, 0x60000000)
        self.assertEqual(snapshot.local_object_pointer_address, local_parent + 0xAF0)

    def test_discover_resolves_global_parent_from_pattern(self) -> None:
        mem = SparseMemory(module_base=0x10000000, module_size=0x4000)
        local_parent_slot = mem.module.base + 0x3000
        local_parent = 0x70000000
        player_obj = 0x60000000
        instruction = mem.module.base + 0x1000
        self.write_local_parent_pattern(mem, LOCAL_PARENT_PATTERN_LONG, instruction, local_parent_slot)
        mem.write_u64(local_parent_slot, local_parent)
        mem.write_u64(local_parent + 0xAF0, player_obj)
        self.write_player_object(mem, player_obj)

        player = Player(mem)
        snapshot = player.discover(max_count=2)

        self.assertEqual(player.local_parent_static_offset(), 0x3000)
        self.assertIsNotNone(snapshot)
        assert snapshot is not None
        self.assertEqual(snapshot.object_address, player_obj)
        self.assertEqual(snapshot.local_parent_address, local_parent)
        self.assertEqual(snapshot.local_object_pointer_address, local_parent + 0xAF0)

    def test_discover_falls_back_to_medium_pattern(self) -> None:
        mem = SparseMemory(module_base=0x10000000, module_size=0x4000)
        local_parent_slot = mem.module.base + 0x2800
        local_parent = 0x70000000
        player_obj = 0x60000000
        self.write_local_parent_pattern(mem, LOCAL_PARENT_PATTERN_MEDIUM, mem.module.base + 0x1000, local_parent_slot)
        mem.write_u64(local_parent_slot, local_parent)
        mem.write_u64(local_parent + 0xAF0, player_obj)
        self.write_player_object(mem, player_obj)

        player = Player(mem)
        snapshot = player.discover(max_count=2)

        self.assertEqual(player.local_parent_static_offset(), 0x2800)
        self.assertIsNotNone(snapshot)
        assert snapshot is not None
        self.assertEqual(snapshot.object_address, player_obj)

    def test_discover_raises_when_parent_patterns_fail(self) -> None:
        mem = SparseMemory(module_base=0x10000000, module_size=0x4000)

        with self.assertRaises(RuntimeError):
            Player(mem).discover(max_count=2)

    def test_discover_does_not_fallback_to_hash_list(self) -> None:
        mem = self.build_memory()
        mem.write_u64(mem.module.base + 0x3000, 0)

        snapshot = Player(mem).discover(max_count=2)

        self.assertIsNone(snapshot)

    def test_snapshot_returns_empty_when_player_not_found(self) -> None:
        mem = self.build_memory()
        mem.write_float(0x60000000 + 0x300, 4.0)

        snapshot = Player(mem).snapshot(max_count=2)

        self.assertEqual(snapshot.object_address, 0)
        self.assertIsNone(snapshot.position)
        self.assertIsNone(snapshot.camera)


if __name__ == "__main__":
    unittest.main()
