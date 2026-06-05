from __future__ import annotations

import struct
from dataclasses import dataclass


@dataclass(frozen=True)
class FakeModuleInfo:
    name: str
    base: int
    size: int
    path: str = ""


class SparseMemory:
    def __init__(self, module_base: int = 0x10000000, module_size: int = 0x2000000) -> None:
        self.data: dict[int, int] = {}
        self.module = FakeModuleInfo("Trove.exe", module_base, module_size)

    def module_info(self, _module_name: str) -> FakeModuleInfo:
        return self.module

    def read_bytes(self, address: int, size: int) -> bytes:
        return bytes(self.data.get(address + idx, 0) for idx in range(size))

    def write_bytes(self, address: int, payload: bytes) -> None:
        for idx, value in enumerate(payload):
            self.data[address + idx] = value

    def write_u32(self, address: int, value: int) -> None:
        self.write_bytes(address, struct.pack("<I", value))

    def write_i32(self, address: int, value: int) -> None:
        self.write_bytes(address, struct.pack("<i", value))

    def write_u64(self, address: int, value: int) -> None:
        self.write_bytes(address, struct.pack("<Q", value))

    def write_float(self, address: int, value: float) -> None:
        self.write_bytes(address, struct.pack("<f", value))

    def write_double(self, address: int, value: float) -> None:
        self.write_bytes(address, struct.pack("<d", value))

    def write_c_string(self, address: int, value: str) -> None:
        self.write_bytes(address, value.encode("utf-8") + b"\x00")

    def read_u8(self, address: int) -> int:
        return self.read_bytes(address, 1)[0]

    def read_u32(self, address: int) -> int:
        return struct.unpack("<I", self.read_bytes(address, 4))[0]

    def read_i32(self, address: int) -> int:
        return struct.unpack("<i", self.read_bytes(address, 4))[0]

    def read_u64(self, address: int) -> int:
        return struct.unpack("<Q", self.read_bytes(address, 8))[0]

    def read_ptr(self, address: int) -> int:
        return self.read_u64(address)

    def read_float(self, address: int) -> float:
        return struct.unpack("<f", self.read_bytes(address, 4))[0]

    def read_double(self, address: int) -> float:
        return struct.unpack("<d", self.read_bytes(address, 8))[0]

    def read_c_string(self, address: int, max_len: int = 256, encoding: str = "utf-8") -> str:
        payload = bytearray()
        for idx in range(max_len):
            value = self.read_u8(address + idx)
            if value == 0:
                break
            payload.append(value)
        return payload.decode(encoding)

    def resolve_ptr_chain(self, base: int, offsets: list[int]) -> int:
        if not offsets:
            return base
        address = base + offsets[0]
        for offset in offsets[1:]:
            address = self.read_ptr(address)
            if address == 0:
                return 0
            address += offset
        return address

    def aob_scan_module(self, _module_name: str, pattern: str) -> list[int]:
        from troveautopy.core.pattern import find_aob, parse_aob

        data = self.read_bytes(self.module.base, self.module.size)
        return [self.module.base + offset for offset in find_aob(data, parse_aob(pattern))]
