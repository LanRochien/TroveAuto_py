from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class StaticOffsetResolver:
    module_name: str
    offset: int

    def resolve(self, mem) -> int:
        module = mem.module_info(self.module_name)
        return module.base + self.offset


@dataclass(frozen=True)
class PointerChainResolver:
    module_name: str
    offsets: list[int]

    def resolve(self, mem) -> int:
        module = mem.module_info(self.module_name)
        return mem.resolve_ptr_chain(module.base, self.offsets)


@dataclass(frozen=True)
class PatternResolver:
    module_name: str
    pattern: str
    instruction_offset: int = 0
    rip_offset: int | None = None
    instruction_length: int | None = None
    add: int = 0
    dereference: bool = False

    def resolve(self, mem) -> int:
        hits = mem.aob_scan_module(self.module_name, self.pattern)
        if len(hits) != 1:
            raise RuntimeError(
                f"Pattern expected exactly one hit, got {len(hits)} for {self.pattern!r}"
            )
        address = hits[0] + self.instruction_offset
        if self.rip_offset is not None:
            if self.instruction_length is None:
                raise ValueError("instruction_length is required for RIP-relative resolving")
            disp = mem.read_i32(address + self.rip_offset)
            address = address + self.instruction_length + disp
        address += self.add
        return mem.read_ptr(address) if self.dereference else address
