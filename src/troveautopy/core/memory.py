from __future__ import annotations

import ctypes
import re
import struct
from ctypes import wintypes
from dataclasses import dataclass
from typing import Iterable

from .pattern import parse_aob, find_aob


PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_VM_OPERATION = 0x0008
PROCESS_VM_READ = 0x0010
PROCESS_VM_WRITE = 0x0020
PROCESS_READ_ACCESS = PROCESS_QUERY_INFORMATION | PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_VM_READ
PROCESS_WRITE_ACCESS = PROCESS_READ_ACCESS | PROCESS_VM_WRITE | PROCESS_VM_OPERATION
TH32CS_SNAPPROCESS = 0x00000002
TH32CS_SNAPMODULE = 0x00000008
TH32CS_SNAPMODULE32 = 0x00000010
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
MEM_COMMIT = 0x1000
PAGE_GUARD = 0x100
PAGE_NOACCESS = 0x01


class MemoryReadError(RuntimeError):
    pass


class ProcessNotFoundError(RuntimeError):
    pass


class WindowsApiError(RuntimeError):
    pass


@dataclass(frozen=True)
class ModuleInfo:
    name: str
    base: int
    size: int
    path: str


@dataclass(frozen=True)
class ProcessInfo:
    pid: int
    name: str


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.POINTER(wintypes.ULONG)),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


class MODULEENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("th32ModuleID", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("GlblcntUsage", wintypes.DWORD),
        ("ProccntUsage", wintypes.DWORD),
        ("modBaseAddr", ctypes.POINTER(wintypes.BYTE)),
        ("modBaseSize", wintypes.DWORD),
        ("hModule", wintypes.HMODULE),
        ("szModule", wintypes.WCHAR * 256),
        ("szExePath", wintypes.WCHAR * 260),
    ]


class MEMORY_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BaseAddress", ctypes.c_void_p),
        ("AllocationBase", ctypes.c_void_p),
        ("AllocationProtect", wintypes.DWORD),
        ("RegionSize", ctypes.c_size_t),
        ("State", wintypes.DWORD),
        ("Protect", wintypes.DWORD),
        ("Type", wintypes.DWORD),
    ]


kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

OpenProcess = kernel32.OpenProcess
OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
OpenProcess.restype = wintypes.HANDLE

CloseHandle = kernel32.CloseHandle
CloseHandle.argtypes = [wintypes.HANDLE]
CloseHandle.restype = wintypes.BOOL

ReadProcessMemory = kernel32.ReadProcessMemory
ReadProcessMemory.argtypes = [
    wintypes.HANDLE,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.POINTER(ctypes.c_size_t),
]
ReadProcessMemory.restype = wintypes.BOOL

WriteProcessMemory = kernel32.WriteProcessMemory
WriteProcessMemory.argtypes = [
    wintypes.HANDLE,
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.c_size_t,
    ctypes.POINTER(ctypes.c_size_t),
]
WriteProcessMemory.restype = wintypes.BOOL

CreateToolhelp32Snapshot = kernel32.CreateToolhelp32Snapshot
CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
CreateToolhelp32Snapshot.restype = wintypes.HANDLE

Process32FirstW = kernel32.Process32FirstW
Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
Process32FirstW.restype = wintypes.BOOL

Process32NextW = kernel32.Process32NextW
Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
Process32NextW.restype = wintypes.BOOL

Module32FirstW = kernel32.Module32FirstW
Module32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MODULEENTRY32W)]
Module32FirstW.restype = wintypes.BOOL

Module32NextW = kernel32.Module32NextW
Module32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MODULEENTRY32W)]
Module32NextW.restype = wintypes.BOOL

VirtualQueryEx = kernel32.VirtualQueryEx
VirtualQueryEx.argtypes = [
    wintypes.HANDLE,
    ctypes.c_void_p,
    ctypes.POINTER(MEMORY_BASIC_INFORMATION),
    ctypes.c_size_t,
]
VirtualQueryEx.restype = ctypes.c_size_t


def _raise_last_error(message: str) -> None:
    code = ctypes.get_last_error()
    raise WindowsApiError(f"{message}; GetLastError={code}")


class ProcessMemory:
    """64-bit aware Windows process memory reader/writer."""

    def __init__(self, pid: int, handle: int | None = None, writable: bool = False) -> None:
        self.pid = pid
        access = PROCESS_WRITE_ACCESS if writable else PROCESS_READ_ACCESS
        self.handle = handle or OpenProcess(access, False, pid)
        if not self.handle:
            _raise_last_error(f"OpenProcess failed for pid={pid}")
        self.pointer_size = ctypes.sizeof(ctypes.c_void_p)

    def close(self) -> None:
        if self.handle:
            CloseHandle(self.handle)
            self.handle = None

    def __enter__(self) -> "ProcessMemory":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    @classmethod
    def by_name(cls, name_pattern: str) -> "ProcessMemory":
        processes = list_processes(name_pattern)
        if not processes:
            raise ProcessNotFoundError(f"No process matched {name_pattern!r}")
        return cls(processes[0].pid)

    def read_bytes(self, address: int, size: int) -> bytes:
        if size < 0:
            raise ValueError("size must be non-negative")
        buffer = (ctypes.c_ubyte * size)()
        read = ctypes.c_size_t()
        ok = ReadProcessMemory(
            self.handle,
            ctypes.c_void_p(address),
            buffer,
            size,
            ctypes.byref(read),
        )
        if not ok or read.value != size:
            raise MemoryReadError(f"ReadProcessMemory failed at 0x{address:X} size={size}")
        return bytes(buffer)

    def write_bytes(self, address: int, data: bytes) -> None:
        buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
        written = ctypes.c_size_t()
        ok = WriteProcessMemory(
            self.handle,
            ctypes.c_void_p(address),
            buffer,
            len(data),
            ctypes.byref(written),
        )
        if not ok or written.value != len(data):
            _raise_last_error(f"WriteProcessMemory failed at 0x{address:X}")

    def read_u8(self, address: int) -> int:
        return struct.unpack("<B", self.read_bytes(address, 1))[0]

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
        data = bytearray()
        for idx in range(max_len):
            char = self.read_u8(address + idx)
            if char == 0:
                break
            data.append(char)
        return data.decode(encoding, errors="replace")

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

    def module_info(self, module_name: str) -> ModuleInfo:
        for module in list_modules(self.pid):
            if module.name.lower() == module_name.lower():
                return module
        raise ProcessNotFoundError(f"Module {module_name!r} not found in pid={self.pid}")

    def aob_scan(self, start: int, size: int, pattern: str) -> list[int]:
        parsed = parse_aob(pattern)
        data = self.read_bytes(start, size)
        return [start + offset for offset in find_aob(data, parsed)]

    def aob_scan_module(self, module_name: str, pattern: str) -> list[int]:
        module = self.module_info(module_name)
        return self.aob_scan(module.base, module.size, pattern)


def list_processes(name_pattern: str | None = None) -> list[ProcessInfo]:
    regex = re.compile(name_pattern, re.IGNORECASE) if name_pattern else None
    snapshot = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snapshot == INVALID_HANDLE_VALUE:
        _raise_last_error("CreateToolhelp32Snapshot(process) failed")
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        items: list[ProcessInfo] = []
        if not Process32FirstW(snapshot, ctypes.byref(entry)):
            return items
        while True:
            name = entry.szExeFile
            if regex is None or regex.fullmatch(name) or regex.search(name):
                items.append(ProcessInfo(entry.th32ProcessID, name))
            if not Process32NextW(snapshot, ctypes.byref(entry)):
                break
        return items
    finally:
        CloseHandle(snapshot)


def list_modules(pid: int) -> list[ModuleInfo]:
    snapshot = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid)
    if snapshot == INVALID_HANDLE_VALUE:
        _raise_last_error("CreateToolhelp32Snapshot(module) failed")
    try:
        entry = MODULEENTRY32W()
        entry.dwSize = ctypes.sizeof(MODULEENTRY32W)
        modules: list[ModuleInfo] = []
        if not Module32FirstW(snapshot, ctypes.byref(entry)):
            return modules
        while True:
            modules.append(
                ModuleInfo(
                    name=entry.szModule,
                    base=ctypes.addressof(entry.modBaseAddr.contents),
                    size=entry.modBaseSize,
                    path=entry.szExePath,
                )
            )
            if not Module32NextW(snapshot, ctypes.byref(entry)):
                break
        return modules
    finally:
        CloseHandle(snapshot)


def iter_committed_regions(mem: ProcessMemory, start: int, end: int) -> Iterable[tuple[int, int]]:
    current = start
    mbi = MEMORY_BASIC_INFORMATION()
    while current < end:
        result = VirtualQueryEx(
            mem.handle,
            ctypes.c_void_p(current),
            ctypes.byref(mbi),
            ctypes.sizeof(mbi),
        )
        if result == 0:
            break
        base = int(mbi.BaseAddress or 0)
        size = int(mbi.RegionSize)
        region_end = base + size
        if mbi.State == MEM_COMMIT and not (mbi.Protect & (PAGE_NOACCESS | PAGE_GUARD)):
            yield max(base, start), min(region_end, end) - max(base, start)
        current = max(region_end, current + 0x1000)
