from __future__ import annotations

import argparse
import sqlite3
from dataclasses import dataclass
from typing import Sequence

from troveautopy.core.memory import ModuleInfo, ProcessMemory
from troveautopy.game.offsets import TroveLayout
from troveautopy.game.player import Player


@dataclass(frozen=True)
class PointerScanResult:
    result_id: int
    module_name: str
    module_offset: int
    offsets_ce_order: tuple[int, ...]

    @property
    def offsets_walk_order(self) -> tuple[int, ...]:
        return tuple(reversed(self.offsets_ce_order))


@dataclass(frozen=True)
class ChainStep:
    pointer_address: int
    pointer_value: int
    offset: int
    result_address: int


@dataclass(frozen=True)
class ChainValue:
    result: PointerScanResult
    target_address: int
    current_health: int | None
    max_health: int | None
    steps: tuple[ChainStep, ...]
    error: str = ""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Verify Cheat Engine pointer scan sqlite results against live Trove memory")
    parser.add_argument("sqlite", help="CE pointer scan sqlite export path")
    parser.add_argument("--process", default="Trove_x64.exe", help="Process name regex, default: Trove_x64.exe")
    parser.add_argument("--module", default="Trove_x64.exe", help="Main game module name, default: Trove_x64.exe")
    parser.add_argument("--limit", type=int, default=None, help="Optional bucket limit used only for player debug info")
    parser.add_argument("--expected-health", type=int, default=None, help="Optional displayed current health")
    parser.add_argument("--expected-max-health", type=int, default=None, help="Optional displayed max health")
    parser.add_argument("--health-tolerance", type=int, default=2, help="Integer tolerance for expected health checks")
    parser.add_argument("--show-all", action="store_true", help="Print dead and nonmatching chains too")
    parser.add_argument("--only-module", default="", help="Optional module name filter, e.g. Trove_x64.exe")
    parser.add_argument("--max-results", type=int, default=80, help="Maximum rows to print")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    results = read_pointer_scan(args.sqlite)
    if args.only_module:
        results = [item for item in results if item.module_name.lower() == args.only_module.lower()]

    layout = TroveLayout(module_name=args.module)
    with ProcessMemory.by_name(args.process) as mem:
        modules = {module.name.lower(): module for module in list_live_modules(mem)}
        player_snapshot = Player(mem, layout).discover(max_count=args.limit)
        if player_snapshot is None:
            print("player=n/a")
            return 1

        known = known_player_addresses(mem, layout, player_snapshot)
        print_player_context(player_snapshot, known)
        print("")

        values = [resolve_scan_result(mem, modules, result) for result in results]
        values.sort(key=lambda item: rank_chain(item, args, known))

        printed = 0
        for value in values:
            status = classify_chain(value, args)
            if not args.show_all and status == "dead":
                continue
            if not args.show_all and args.expected_health is not None and status != "match":
                continue
            print_chain(value, status, known)
            printed += 1
            if printed >= args.max_results:
                break

        if printed == 0:
            print("no chains matched the current filters")
    return 0


def read_pointer_scan(path: str) -> list[PointerScanResult]:
    con = sqlite3.connect(path)
    try:
        modules: dict[tuple[int, int], str] = {}
        for ptrid, moduleid, name in con.execute("select ptrid, moduleid, name from modules"):
            modules[(int(ptrid), int(moduleid))] = str(name)

        items: list[PointerScanResult] = []
        rows = con.execute(
            "select ptrid, resultid, offsetcount, moduleid, moduleoffset, "
            "offset1, offset2, offset3, offset4, offset5 from results"
        )
        for row in rows:
            ptrid, resultid, offsetcount, moduleid, moduleoffset, *raw_offsets = row
            count = int(offsetcount or 0)
            offsets = tuple(int(value) for value in raw_offsets[:count] if value is not None)
            items.append(
                PointerScanResult(
                    result_id=int(resultid),
                    module_name=modules.get((int(ptrid), int(moduleid)), f"module#{moduleid}"),
                    module_offset=int(moduleoffset),
                    offsets_ce_order=offsets,
                )
            )
        return items
    finally:
        con.close()


def list_live_modules(mem: ProcessMemory) -> list[ModuleInfo]:
    from troveautopy.core.memory import list_modules

    return list_modules(mem.pid)


def resolve_scan_result(
    mem: ProcessMemory,
    modules: dict[str, ModuleInfo],
    result: PointerScanResult,
) -> ChainValue:
    module = modules.get(result.module_name.lower())
    if module is None:
        return ChainValue(result, 0, None, None, (), f"module {result.module_name!r} is not loaded")

    address = module.base + result.module_offset
    steps: list[ChainStep] = []
    try:
        for offset in result.offsets_walk_order:
            pointer_value = mem.read_ptr(address)
            if pointer_value == 0:
                return ChainValue(result, 0, None, None, tuple(steps), f"null pointer at 0x{address:X}")
            next_address = pointer_value + offset
            steps.append(ChainStep(address, pointer_value, offset, next_address))
            address = next_address
        current = mem.read_u64(address)
        maximum = mem.read_u64(address + 8)
        return ChainValue(result, address, current, maximum, tuple(steps))
    except Exception as exc:
        return ChainValue(result, address, None, None, tuple(steps), str(exc))


def known_player_addresses(mem: ProcessMemory, layout: TroveLayout, snapshot) -> dict[str, int]:
    obj = snapshot.object_address
    component_vector = safe_ptr(mem, obj + layout.entity.component_vector)
    transform = safe_ptr(mem, component_vector + layout.entity.transform_component) if component_vector else 0
    stats = safe_ptr(mem, component_vector + layout.entity.stats_component) if component_vector else 0
    level_component = safe_ptr(mem, component_vector + layout.entity.level_component) if component_vector else 0
    return {
        "local_parent": snapshot.local_parent_address,
        "local_object_slot": snapshot.local_object_pointer_address,
        "player_obj": obj,
        "component_vector": component_vector,
        "transform": transform,
        "stats": stats,
        "level_component": level_component,
    }


def print_player_context(snapshot, known: dict[str, int]) -> None:
    print("player:")
    print(
        f"  object=0x{snapshot.object_address:X} name={snapshot.name!r} "
        f"source={snapshot.source or 'n/a'}"
    )
    for name, address in known.items():
        print(f"  {name}=0x{address:X}")


def classify_chain(value: ChainValue, args) -> str:
    if value.error or value.current_health is None:
        return "dead"
    if args.expected_health is None:
        return "live"
    if abs(value.current_health - args.expected_health) > args.health_tolerance:
        return "wrong-current"
    if args.expected_max_health is not None and value.max_health is not None:
        if abs(value.max_health - args.expected_max_health) > args.health_tolerance:
            return "wrong-max"
    return "match"


def rank_chain(value: ChainValue, args, known: dict[str, int]) -> tuple[int, int, str, int]:
    status = classify_chain(value, args)
    status_score = {"match": 0, "live": 1, "wrong-max": 2, "wrong-current": 3, "dead": 9}.get(status, 8)
    module_score = 0 if value.result.module_name.lower() == "trove_x64.exe" else 3
    relation_score = 0 if chain_relation_hits(value, known) else 2
    return status_score + module_score + relation_score, len(value.result.offsets_ce_order), value.result.module_name.lower(), value.result.result_id


def print_chain(value: ChainValue, status: str, known: dict[str, int]) -> None:
    result = value.result
    ce_offsets = ",".join(f"0x{offset:X}" for offset in result.offsets_ce_order)
    walk_offsets = ",".join(f"0x{offset:X}" for offset in result.offsets_walk_order)
    print(
        f"[{status}] id={result.result_id} {result.module_name}+0x{result.module_offset:X} "
        f"ce_offsets={ce_offsets}"
    )
    print(f"  walk_order={walk_offsets}")
    if value.error:
        print(f"  error={value.error}")
        return
    print(
        f"  target=0x{value.target_address:X} "
        f"current={value.current_health} max={value.max_health}"
    )
    hits = chain_relation_hits(value, known)
    if hits:
        print("  known-relations: " + ", ".join(hits))
    for step in value.steps:
        relation = describe_known(step.pointer_value, known) or describe_known(step.result_address, known)
        suffix = f"  {relation}" if relation else ""
        print(
            f"    [0x{step.pointer_address:X}] -> 0x{step.pointer_value:X}; "
            f"+0x{step.offset:X} => 0x{step.result_address:X}{suffix}"
        )


def chain_relation_hits(value: ChainValue, known: dict[str, int]) -> list[str]:
    hits: list[str] = []
    for step in value.steps:
        for label, address in known.items():
            if not address:
                continue
            if step.pointer_value == address:
                hits.append(f"ptr->{label}")
            if step.result_address == address:
                hits.append(f"addr->{label}")
            diff = step.result_address - address
            if 0 <= diff <= 0x2000:
                hits.append(f"addr={label}+0x{diff:X}")
    return sorted(set(hits))


def describe_known(address: int, known: dict[str, int]) -> str:
    for label, base in known.items():
        if address == base:
            return label
        diff = address - base
        if 0 <= diff <= 0x2000:
            return f"{label}+0x{diff:X}"
    return ""


def safe_ptr(mem: ProcessMemory, address: int) -> int:
    try:
        return mem.read_ptr(address)
    except Exception:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
