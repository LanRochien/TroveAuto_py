from __future__ import annotations

import argparse
from dataclasses import dataclass
from math import atan2, isfinite, sqrt
from time import sleep
from typing import Sequence

from troveautopy.core.memory import ProcessMemory
from troveautopy.game.offsets import TroveLayout
from troveautopy.game.player import Player


@dataclass(frozen=True)
class FloatField:
    offset: int
    value: float


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Read-only Trove x64 local-player field candidate probe")
    parser.add_argument("--process", default="Trove_x64.exe", help="Process name regex, default: Trove_x64.exe")
    parser.add_argument("--module", default="Trove_x64.exe", help="Main module name, default: Trove_x64.exe")
    parser.add_argument("--limit", type=int, default=None, help="Optional bucket limit used only to locate node debug info")
    parser.add_argument("--string-window", type=lambda value: int(value, 0), default=0x1400, help="Pointer scan window on parent/player")
    parser.add_argument("--float-window", type=lambda value: int(value, 0), default=0x500, help="Float scan window on player/transform")
    parser.add_argument("--angle-epsilon", type=float, default=0.02, help="Allowed radians difference for camera angle candidates")
    parser.add_argument("--sample-seconds", type=float, default=0.0, help="If >0, sample float triples twice to find changed vector candidates")
    parser.add_argument("--expected-health", type=float, default=None, help="Optional displayed health value for nearby numeric search")
    parser.add_argument("--health-epsilon", type=float, default=1.0, help="Allowed difference for expected health candidates")
    parser.add_argument("--health-address", action="append", type=parse_ce_address, default=[], help="Known CE health address, repeatable. Bare values are treated as hex.")
    parser.add_argument("--health-base-ref", action="append", type=parse_ce_address, default=[], help="Address that stores health_base, repeatable. Bare values are treated as hex.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    layout = TroveLayout(module_name=args.module)
    with ProcessMemory.by_name(args.process) as mem:
        player_reader = Player(mem, layout)
        snapshot = player_reader.discover(max_count=args.limit)
        if snapshot is None:
            print("player=n/a")
            return 1

        obj = snapshot.object_address
        parent = snapshot.local_parent_address
        component_vector = safe_ptr(mem, obj + layout.entity.component_vector)
        transform = safe_ptr(mem, component_vector + layout.entity.transform_component) if component_vector else 0
        stats = safe_ptr(mem, component_vector + layout.entity.stats_component) if component_vector else 0
        level_component = safe_ptr(mem, component_vector + layout.entity.level_component) if component_vector else 0

        print_core(snapshot, component_vector, transform, stats, level_component)
        print("")
        print_string_candidates(mem, "parent", parent, args.string_window)
        print_string_candidates(mem, "player_obj", obj, args.string_window)

        print("")
        print_health_candidates(mem, obj, component_vector, stats, args.expected_health, args.health_epsilon)
        if args.health_address:
            print("")
            print_known_health_addresses(
                mem,
                args.health_address,
                (
                    ("parent", parent),
                    ("player_obj", obj),
                    ("component_vector", component_vector),
                    ("transform", transform),
                    ("stats", stats),
                    ("level_component", level_component),
                ),
                args.float_window,
            )
        if args.health_base_ref:
            print("")
            print_health_base_ref_analysis(
                mem,
                args.health_base_ref,
                (
                    ("parent", parent),
                    ("player_obj", obj),
                    ("component_vector", component_vector),
                    ("transform", transform),
                    ("stats", stats),
                    ("level_component", level_component),
                ),
            )

        print("")
        print_camera_angle_candidates(
            mem,
            (
                ("parent", parent),
                ("player_obj", obj),
                ("component_vector", component_vector),
                ("transform", transform),
                ("stats", stats),
            ),
            snapshot.camera,
            args.float_window,
            args.angle_epsilon,
        )

        if args.sample_seconds > 0:
            print("")
            for label, base in (
                ("parent", parent),
                ("player_obj", obj),
                ("component_vector", component_vector),
                ("transform", transform),
                ("stats", stats),
            ):
                if base:
                    print_changed_float_triples(mem, label, base, args.float_window, args.sample_seconds)
    return 0


def print_core(snapshot, component_vector: int, transform: int, stats: int, level_component: int) -> None:
    pos = snapshot.position
    camera = snapshot.camera
    print("core:")
    print(
        f"  player_obj=0x{snapshot.object_address:X} source={snapshot.source or 'n/a'} "
        f"node=0x{snapshot.node_address:X} bucket={snapshot.bucket} depth={snapshot.depth} "
        f"name={snapshot.name!r}"
    )
    print(
        f"  local_parent=0x{snapshot.local_parent_address:X} "
        f"local_object_slot=0x{snapshot.local_object_pointer_address:X}"
    )
    print(
        f"  component_vector=0x{component_vector:X} transform=0x{transform:X} "
        f"stats=0x{stats:X} level_component=0x{level_component:X}"
    )
    if pos is not None:
        print(f"  position x,z,y={pos.x:.3f},{pos.y:.3f},{pos.z:.3f}")
    if camera is not None:
        yaw = atan2(camera.x, camera.z)
        pitch = atan2(-camera.y, sqrt(camera.x * camera.x + camera.z * camera.z))
        print(
            f"  camera={camera.x:.6f},{camera.y:.6f},{camera.z:.6f} "
            f"len={snapshot.camera_length:.6f} yaw_h={yaw:.6f} pitch_v={pitch:.6f}"
        )
    print(f"  scale={format_optional(snapshot.scale, 3)} entity_health_chain={format_optional(snapshot.health, 0)}")


def print_string_candidates(mem, label: str, base: int, window: int) -> None:
    print(f"{label} string pointer candidates:")
    if not base:
        print("  n/a")
        return
    found = 0
    for offset in range(0, window + 1, 8):
        ptr = safe_ptr(mem, base + offset)
        if not plausible_ptr(ptr):
            continue
        text = safe_string(mem, ptr, 96)
        if looks_player_string(text):
            print(f"  +0x{offset:X} -> 0x{ptr:X} {text!r}")
            found += 1
    if not found:
        print("  none")


def print_health_candidates(mem, obj: int, component_vector: int, stats: int, expected: float | None, epsilon: float) -> None:
    print("health candidates:")
    if stats:
        d = safe_double(mem, stats + 0xD8)
        f = safe_float(mem, stats + 0xD8)
        u = safe_u32(mem, stats + 0xD8)
        print(f"  known entity chain [[obj+0x130]+0x108]+0xD8 at 0x{stats + 0xD8:X}: double={format_optional(d, 3)} float={format_optional(f, 3)} u32={u}")
    else:
        print("  known entity chain stats component is null")

    if expected is None:
        print("  pass --expected-health VALUE to scan exact-ish float/double/u32 candidates")
        return

    ranges = (("player_obj", obj, 0x2000), ("component_vector", component_vector, 0x1000), ("stats", stats, 0x1000))
    for label, base, window in ranges:
        if not base:
            continue
        for offset in range(0, window + 1, 4):
            f = safe_float(mem, base + offset)
            if f is not None and abs(f - expected) <= epsilon:
                print(f"  {label}+0x{offset:X} float at 0x{base + offset:X} = {f:.3f}")
            if offset % 8 == 0:
                d = safe_double(mem, base + offset)
                if d is not None and abs(d - expected) <= epsilon:
                    print(f"  {label}+0x{offset:X} double at 0x{base + offset:X} = {d:.3f}")
            u = safe_u32(mem, base + offset)
            if u is not None and abs(float(u) - expected) <= epsilon:
                    print(f"  {label}+0x{offset:X} u32 at 0x{base + offset:X} = {u}")


def print_known_health_addresses(mem, addresses: list[int], ranges: tuple[tuple[str, int], ...], window: int) -> None:
    print("known health address analysis:")
    for address in addresses:
        print(f"  address=0x{address:X}")
        print(
            f"    float={format_optional(safe_float(mem, address), 3)} "
            f"double={format_optional(safe_double(mem, address), 3)} "
            f"u32={safe_u32(mem, address)}"
        )
        for label, base in ranges:
            if not base:
                continue
            diff = address - base
            if 0 <= diff <= window:
                print(f"    direct {label}+0x{diff:X}")

        pointer_hits = []
        for label, base in ranges:
            if not base:
                continue
            for ptr_offset in range(0, window + 1, 8):
                ptr = safe_ptr(mem, base + ptr_offset)
                if not plausible_ptr(ptr):
                    continue
                for field_offset in range(0, 0x1000 + 1, 8):
                    if ptr + field_offset == address:
                        pointer_hits.append((label, ptr_offset, ptr, field_offset))
        if pointer_hits:
            for label, ptr_offset, ptr, field_offset in pointer_hits[:40]:
                print(
                    f"    chain [{label}+0x{ptr_offset:X}] -> 0x{ptr:X}; "
                    f"[+0x{field_offset:X}] -> health"
                )
        else:
            print("    no local pointer chain found in scanned windows")


def print_health_base_ref_analysis(mem, refs: list[int], ranges: tuple[tuple[str, int], ...]) -> None:
    print("health_base ref analysis:")
    for ref in refs:
        value = safe_ptr(mem, ref)
        print(f"  ref=0x{ref:X} value=0x{value:X}")
        for label, base in ranges:
            if not base:
                continue
            diff = ref - base
            if -0x20000000 <= diff <= 0x20000000:
                sign = "+" if diff >= 0 else "-"
                print(f"    ref is {label}{sign}0x{abs(diff):X}")


def print_camera_angle_candidates(mem, ranges: tuple[tuple[str, int], ...], camera, window: int, epsilon: float) -> None:
    print("camera angle candidates:")
    if camera is None:
        print("  camera vector missing")
        return
    yaw = atan2(camera.x, camera.z)
    pitch = atan2(-camera.y, sqrt(camera.x * camera.x + camera.z * camera.z))
    print(f"  expected yaw_h~{yaw:.6f} pitch_v~{pitch:.6f}")
    for label, base in ranges:
        if not base:
            continue
        candidates = scan_float_values(mem, base, window)
        hits = [
            field for field in candidates
            if abs(angle_delta(field.value, yaw)) <= epsilon or abs(angle_delta(field.value, pitch)) <= epsilon
        ]
        print(f"  {label}:")
        if not hits:
            print("    none")
            continue
        for field in hits[:40]:
            tag = []
            if abs(angle_delta(field.value, yaw)) <= epsilon:
                tag.append("yaw")
            if abs(angle_delta(field.value, pitch)) <= epsilon:
                tag.append("pitch")
            print(f"    +0x{field.offset:X} at 0x{base + field.offset:X} float={field.value:.6f} {'/'.join(tag)}")


def print_changed_float_triples(mem, label: str, base: int, window: int, seconds: float) -> None:
    print(f"{label} changed float triples over {seconds:.2f}s:")
    first = scan_float_values(mem, base, window)
    sleep(seconds)
    second_map = {field.offset: field.value for field in scan_float_values(mem, base, window)}
    triples: list[tuple[int, tuple[float, float, float], tuple[float, float, float], float]] = []
    first_map = {field.offset: field.value for field in first}
    for offset in range(0, window - 8, 4):
        before = tuple(first_map.get(offset + idx * 4) for idx in range(3))
        after = tuple(second_map.get(offset + idx * 4) for idx in range(3))
        if any(value is None for value in before + after):
            continue
        diff = sqrt(sum((after[idx] - before[idx]) ** 2 for idx in range(3)))
        if 0.001 <= diff <= 10000:
            triples.append((offset, before, after, diff))
    triples.sort(key=lambda item: item[3], reverse=True)
    if not triples:
        print("  none; run with a larger --sample-seconds and move/jump during sampling")
        return
    for offset, before, after, diff in triples[:30]:
        print(
            f"  +0x{offset:X}  "
            f"{before[0]:.3f},{before[1]:.3f},{before[2]:.3f} -> "
            f"{after[0]:.3f},{after[1]:.3f},{after[2]:.3f} diff={diff:.3f}"
        )


def scan_float_values(mem, base: int, window: int) -> list[FloatField]:
    fields: list[FloatField] = []
    for offset in range(0, window + 1, 4):
        value = safe_float(mem, base + offset)
        if value is not None and isfinite(value) and abs(value) < 1_000_000:
            fields.append(FloatField(offset, value))
    return fields


def angle_delta(a: float, b: float) -> float:
    diff = (a - b + 3.141592653589793) % (2 * 3.141592653589793) - 3.141592653589793
    return diff


def safe_ptr(mem, address: int) -> int:
    try:
        return mem.read_ptr(address)
    except Exception:
        return 0


def safe_float(mem, address: int) -> float | None:
    try:
        value = mem.read_float(address)
        return value if isfinite(value) else None
    except Exception:
        return None


def safe_double(mem, address: int) -> float | None:
    try:
        value = mem.read_double(address)
        return value if isfinite(value) else None
    except Exception:
        return None


def safe_u32(mem, address: int) -> int | None:
    try:
        return mem.read_u32(address)
    except Exception:
        return None


def safe_string(mem, address: int, max_len: int) -> str:
    try:
        return mem.read_c_string(address, max_len=max_len)
    except Exception:
        return ""


def plausible_ptr(value: int) -> bool:
    return 0x10000 <= value <= 0x00007FFFFFFFFFFF


def looks_player_string(value: str) -> bool:
    if not value or len(value) < 3:
        return False
    if "/" in value:
        return False
    printable = sum(1 for char in value if 32 <= ord(char) <= 126)
    if printable / len(value) < 0.9:
        return False
    return any(char.isalpha() for char in value)


def format_optional(value: float | None, places: int) -> str:
    if value is None:
        return "n/a"
    return f"{value:.{places}f}"


def parse_ce_address(value: str) -> int:
    text = value.strip()
    if text.lower().startswith("0x"):
        return int(text, 16)
    return int(text, 16)


if __name__ == "__main__":
    raise SystemExit(main())
