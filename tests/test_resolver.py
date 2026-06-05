from __future__ import annotations

import unittest

from troveautopy.core.resolver import PatternResolver, PointerChainResolver, StaticOffsetResolver
from tests.fakes import SparseMemory


class ResolverTests(unittest.TestCase):
    def test_static_offset_resolver(self) -> None:
        mem = SparseMemory(module_base=0x1000)
        resolver = StaticOffsetResolver("Trove.exe", 0x456)
        self.assertEqual(resolver.resolve(mem), 0x1456)

    def test_pointer_chain_resolver_uses_u64(self) -> None:
        mem = SparseMemory(module_base=0x1000)
        mem.write_u64(0x1200, 0xABCDEF0000)
        mem.write_u64(0xABCDEF0030, 0x1234500000)
        resolver = PointerChainResolver("Trove.exe", [0x200, 0x30, 0x8])
        self.assertEqual(resolver.resolve(mem), 0x1234500008)

    def test_pattern_resolver_rip_relative(self) -> None:
        mem = SparseMemory(module_base=0x1000, module_size=0x100)
        # 48 8B 05 disp32 = mov rax, [rip + disp32]
        instruction = 0x1020
        target = 0x1080
        disp = target - (instruction + 7)
        mem.write_bytes(instruction, bytes.fromhex("48 8B 05") + disp.to_bytes(4, "little", signed=True))
        mem.write_u64(target, 0xCAFEBABE0000)
        resolver = PatternResolver(
            "Trove.exe",
            "48 8B 05 ?? ?? ?? ??",
            rip_offset=3,
            instruction_length=7,
            dereference=True,
        )
        self.assertEqual(resolver.resolve(mem), 0xCAFEBABE0000)


if __name__ == "__main__":
    unittest.main()
