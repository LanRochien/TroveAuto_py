from __future__ import annotations

import argparse
import struct
from dataclasses import dataclass
from typing import Iterator, Sequence

from troveautopy.core.memory import ProcessMemory, iter_committed_regions
from troveautopy.game.offsets import TroveLayout
from troveautopy.game.player import Player
from troveautopy.game.world import World


@dataclass(frozen=True)
class PointerReference:
    address: int
    rva: int | None
    value: int
    label: str = ""


@dataclass(frozen=True)
class ModuleChainCandidate:
    module_ref: int
    module_rva: int
    parent: int
    offset: int
    target_ref: int


def find_bytes(data: bytes, needle: bytes) -> Iterator[int]:
    start = data.find(needle)
    while start != -1:
        yield start
        start = data.find(needle, start + 1)


def scan_module_for_qword(
    mem: ProcessMemory,
    module_name: str,
    value: int,
    *,
    aligned_only: bool = True,
    max_hits: int = 50,
) -> list[PointerReference]:
    module = mem.module_info(module_name)
    needle = struct.pack("<Q", value)
    hits: list[PointerReference] = []
    for start, size in iter_committed_regions(mem, module.base, module.base + module.size):
        try:
            data = mem.read_bytes(start, size)
        except Exception:
            continue
        for offset in find_bytes(data, needle):
            address = start + offset
            if aligned_only and address % 8 != 0:
                continue
            hits.append(PointerReference(address=address, rva=address - module.base, value=value))
            if len(hits) >= max_hits:
                return hits
    return hits


def is_plausible_user_pointer(value: int) -> bool:
    return 0x10000 <= value <= 0x00007FFFFFFFFFFF


def collect_module_pointer_values(mem: ProcessMemory, module_name: str) -> dict[int, list[int]]:
    module = mem.module_info(module_name)
    values: dict[int, list[int]] = {}
    for start, size in iter_committed_regions(mem, module.base, module.base + module.size):
        try:
            data = mem.read_bytes(start, size)
        except Exception:
            continue
        for offset in range(0, max(len(data) - 7, 0), 8):
            value = struct.unpack_from("<Q", data, offset)[0]
            if is_plausible_user_pointer(value):
                values.setdefault(value, []).append(start + offset)
    return values


def scan_process_for_qword(
    mem: ProcessMemory,
    value: int,
    *,
    start: int = 0x10000,
    end: int = 0x00007FFFFFFFFFFF,
    aligned_only: bool = True,
    max_hits: int = 200,
) -> list[PointerReference]:
    needle = struct.pack("<Q", value)
    hits: list[PointerReference] = []
    for region_start, size in iter_committed_regions(mem, start, end):
        try:
            data = mem.read_bytes(region_start, size)
        except Exception:
            continue
        for offset in find_bytes(data, needle):
            address = region_start + offset
            if aligned_only and address % 8 != 0:
                continue
            hits.append(PointerReference(address=address, rva=None, value=value))
            if len(hits) >= max_hits:
                return hits
    return hits


def find_one_step_module_chains(
    module_values: dict[int, list[int]],
    referrers: list[PointerReference],
    module_base: int,
    *,
    max_parent_offset: int = 0x400,
    max_hits: int = 50,
) -> list[ModuleChainCandidate]:
    candidates: list[ModuleChainCandidate] = []
    seen: set[tuple[int, int, int]] = set()
    for ref in referrers:
        for offset in range(0, max_parent_offset + 1, 8):
            parent = ref.address - offset
            module_refs = module_values.get(parent)
            if not module_refs:
                continue
            for module_ref in module_refs:
                key = (module_ref, parent, offset)
                if key in seen:
                    continue
                seen.add(key)
                candidates.append(
                    ModuleChainCandidate(
                        module_ref=module_ref,
                        module_rva=module_ref - module_base,
                        parent=parent,
                        offset=offset,
                        target_ref=ref.address,
                    )
                )
                if len(candidates) >= max_hits:
                    return candidates
    return candidates


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Read-only Trove x64 local-player global pointer probe")
    parser.add_argument("--process", default="Trove.exe", help="Process name regex, default: Trove.exe")
    parser.add_argument("--module", default="Trove.exe", help="Main module name, default: Trove.exe")
    parser.add_argument("--limit", type=int, default=None, help="Optional bucket limit used to discover the player")
    parser.add_argument("--max-hits", type=int, default=50, help="Maximum module references to print")
    parser.add_argument("--referrers", action="store_true", help="Scan process memory for qwords pointing to player_obj")
    parser.add_argument("--max-referrers", type=int, default=200, help="Maximum process referrers to print")
    parser.add_argument("--one-step-chains", action="store_true", help="Find [module+RVA] -> parent, [parent+offset] -> player_obj candidates")
    parser.add_argument("--chain-window", type=lambda value: int(value, 0), default=0x400, help="Maximum parent offset for one-step chains")
    parser.add_argument("--unaligned", action="store_true", help="Also print unaligned byte matches")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    layout = TroveLayout(module_name=args.module)
    with ProcessMemory.by_name(args.process) as mem:
        module = mem.module_info(args.module)
        world = World(mem, layout)
        info = world.hash_list_info()
        player_reader = Player(mem, layout)
        snapshot = player_reader.discover_global(max_count=args.limit)
        source = "global"
        if snapshot is None:
            snapshot = player_reader.discover_hash_list(max_count=args.limit)
            source = "hash_list_probe"
        print(f"module=0x{module.base:X} size=0x{module.size:X}")
        print(
            f"owner=0x{info.owner:X} base=0x{info.base:X} "
            f"stride=0x{info.stride:X} count={info.count}"
        )
        if snapshot is None:
            print("player=n/a")
            return 1

        print(
            f"player_obj=0x{snapshot.object_address:X} "
            f"node=0x{snapshot.node_address:X} "
            f"bucket={snapshot.bucket} depth={snapshot.depth} "
            f"source={source}"
        )
        print("direct module qword references:")
        refs = scan_module_for_qword(
            mem,
            args.module,
            snapshot.object_address,
            aligned_only=not args.unaligned,
            max_hits=args.max_hits,
        )
        if not refs:
            print("  none")
        else:
            for ref in refs:
                reread = mem.read_ptr(ref.address)
                status = "ok" if reread == snapshot.object_address else "changed"
                print(f"  {args.module}+0x{ref.rva:X} address=0x{ref.address:X} value=0x{reread:X} {status}")

        referrers: list[PointerReference] = []
        if args.referrers or args.one_step_chains:
            referrers = scan_process_for_qword(
                mem,
                snapshot.object_address,
                aligned_only=not args.unaligned,
                max_hits=args.max_referrers,
            )
            if args.referrers:
                print("process qword referrers:")
                if not referrers:
                    print("  none")
                for ref in referrers:
                    tag = ""
                    if ref.address == snapshot.node_address + 0x10:
                        tag = " node+0x10"
                    elif module.base <= ref.address < module.base + module.size:
                        tag = f" {args.module}+0x{ref.address - module.base:X}"
                    print(f"  address=0x{ref.address:X} value=0x{ref.value:X}{tag}")
        if args.one_step_chains:
            print("one-step module chain candidates:")
            module_values = collect_module_pointer_values(mem, args.module)
            chains = find_one_step_module_chains(
                module_values,
                referrers,
                module.base,
                max_parent_offset=args.chain_window,
                max_hits=args.max_hits,
            )
            if not chains:
                print("  none")
            for chain in chains:
                print(
                    f"  {args.module}+0x{chain.module_rva:X} -> 0x{chain.parent:X}; "
                    f"[+0x{chain.offset:X}] at 0x{chain.target_ref:X} -> player_obj"
                )
        if not refs:
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
