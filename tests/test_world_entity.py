from __future__ import annotations

import unittest

from troveautopy.game.world import World
from tests.fakes import SparseMemory


def write_entity(mem: SparseMemory, obj: int, name: str, x: float, y: float, z: float, health: float, scale: float, level: int) -> None:
    name_owner = obj + 0x1000
    name_text = obj + 0x1100
    component_vector = obj + 0x2000
    transform = obj + 0x3000
    stats = obj + 0x4000
    level_component = obj + 0x5000

    mem.write_u64(obj + 0x98, name_owner)
    mem.write_u64(name_owner, name_text)
    mem.write_c_string(name_text, name)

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


def write_direct_name_entity(mem: SparseMemory, obj: int, name: str, x: float, y: float, z: float, health: float, scale: float, level: int) -> None:
    write_entity(mem, obj, name, x, y, z, health, scale, level)
    name_owner = obj + 0x1000
    mem.write_c_string(name_owner, name)


class WorldEntityTests(unittest.TestCase):
    def build_world_memory(self) -> SparseMemory:
        mem = SparseMemory(module_base=0x10000000)
        owner = 0x20000000
        base = 0x30000000
        stride = 0x20
        count = 3
        linked_node = 0x30000100

        mem.write_u64(mem.module.base + 0x1396BC0, owner)
        mem.write_u64(owner + 0xE0, base)
        mem.write_u64(owner + 0xE8, stride)
        mem.write_u64(owner + 0xF0, count)

        obj0 = 0x50000000
        obj1 = 0x50010000
        obj2 = 0x50020000

        bucket0 = base
        bucket1 = base + stride

        mem.write_u64(bucket0 + 0x00, 0)
        mem.write_u64(bucket0 + 0x10, obj0)

        mem.write_u64(bucket1 + 0x00, linked_node | 1)
        mem.write_u64(bucket1 + 0x10, 0xDEADBEEF)
        mem.write_u64(linked_node + 0x00, 0)
        mem.write_u64(linked_node + 0x10, obj1)

        bucket2 = base + stride * 2
        mem.write_u64(bucket2 + 0x00, 0)
        mem.write_u64(bucket2 + 0x10, obj2)

        write_direct_name_entity(mem, obj0, "npc/pentapod_shadowcaster", 1.0, 2.0, 3.0, 100000000.0, 0.650, 2)
        write_entity(mem, obj1, "portal_dungeonbasic", 10.0, 20.0, 30.0, 0.0, 1.0, 0)
        write_entity(mem, obj2, "npc/biped_crabwarrior", -5.0, 8.5, 12.0, 280000000.0, 0.975, 5)
        return mem

    def test_hash_list_info(self) -> None:
        mem = self.build_world_memory()
        info = World(mem).hash_list_info()
        self.assertEqual(info.owner, 0x20000000)
        self.assertEqual(info.base, 0x30000000)
        self.assertEqual(info.stride, 0x20)
        self.assertEqual(info.count, 3)

    def test_iter_entities_reads_bucket_chain_and_fields(self) -> None:
        mem = self.build_world_memory()
        entities = World(mem).list_entities(max_count=3)
        names = [entity.name for entity in entities]
        self.assertEqual(
            names,
            ["npc/pentapod_shadowcaster", "portal_dungeonbasic", "npc/biped_crabwarrior"],
        )
        self.assertEqual((entities[1].bucket, entities[1].depth), (1, 0))
        self.assertEqual((entities[2].bucket, entities[2].depth), (2, 0))
        self.assertAlmostEqual(entities[0].position.x, 1.0)
        self.assertAlmostEqual(entities[0].position.y, 2.0)
        self.assertAlmostEqual(entities[0].position.z, 3.0)
        self.assertAlmostEqual(entities[2].health, 280000000.0)
        self.assertAlmostEqual(entities[2].scale, 0.975, places=3)
        self.assertEqual(entities[2].level, 5)

    def test_iter_entities_scans_full_count_without_explicit_limit(self) -> None:
        mem = self.build_world_memory()
        entities = World(mem).list_entities()
        self.assertEqual(
            [entity.name for entity in entities],
            ["npc/pentapod_shadowcaster", "portal_dungeonbasic", "npc/biped_crabwarrior"],
        )

    def test_iter_entities_clamps_corrupt_large_bucket_count(self) -> None:
        mem = self.build_world_memory()
        owner = mem.read_ptr(mem.module.base + 0x1396BC0)
        mem.write_u64(owner + 0xF0, 0xFFFFFFFFFFFFFFFF)

        world = World(mem)
        world.max_safe_bucket_count = 2

        entities = world.list_entities()
        self.assertEqual([entity.name for entity in entities], ["npc/pentapod_shadowcaster", "portal_dungeonbasic"])

    def test_prefix_filter(self) -> None:
        mem = self.build_world_memory()
        entities = World(mem).list_entities(max_count=3, name_prefix="npc/")
        self.assertEqual([entity.name for entity in entities], ["npc/pentapod_shadowcaster", "npc/biped_crabwarrior"])


if __name__ == "__main__":
    unittest.main()
