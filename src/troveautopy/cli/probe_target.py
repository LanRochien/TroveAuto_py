from __future__ import annotations

import argparse
from typing import Sequence

from troveautopy.core.memory import ProcessMemory
from troveautopy.game.offsets import TroveLayout
from troveautopy.game.scanner import GameScanner
from troveautopy.targeting.rules import TargetRules


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Read-only Trove x64 target scanner")
    parser.add_argument("--process", default="Trove.exe", help="Process name regex, default: Trove.exe")
    parser.add_argument("--module", default="Trove.exe", help="Main module name, default: Trove.exe")
    parser.add_argument("--limit", type=int, default=None, help="Optional bucket limit; omitted scans the table safely")
    parser.add_argument("--range", dest="max_range", type=float, default=300.0, help="Maximum target range")
    parser.add_argument("--boss-level", type=int, default=4, help="Minimum level treated as boss")
    parser.add_argument("--target", action="append", default=[], help="Regex allowlist target, repeatable")
    parser.add_argument("--exclude", action="append", default=[], help="Regex denylist target, repeatable")
    parser.add_argument("--no-boss", action="store_true", help="Disable boss fallback targets")
    parser.add_argument("--no-plant", action="store_true", help="Disable plant fallback targets")
    parser.add_argument("--no-normal", action="store_true", help="Disable normal npc fallback targets")
    parser.add_argument("--list", action="store_true", help="Print all candidate entities before the best target")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    layout = TroveLayout(module_name=args.module)
    rules = TargetRules(
        max_range=args.max_range,
        boss_level=args.boss_level,
        allow_boss=not args.no_boss,
        allow_plant=not args.no_plant,
        allow_normal=not args.no_normal,
        target_patterns=tuple(args.target),
        exclude_patterns=tuple(args.exclude),
    )
    with ProcessMemory.by_name(args.process) as mem:
        snapshot = GameScanner(mem, layout).scan(max_count=args.limit, rules=rules)
        player = snapshot.player
        pos = player.position
        pos_text = "n/a" if pos is None else f"{pos.x:.3f},{pos.y:.3f},{pos.z:.3f}"
        print(
            f"player_obj=0x{player.object_address:X} "
            f"source={player.source or 'n/a'} pos={pos_text}"
        )
        print(f"entities={len(snapshot.entities)}")

        if args.list:
            for entity in snapshot.entities:
                entity_pos = entity.position
                entity_pos_text = "n/a" if entity_pos is None else f"{entity_pos.x:.2f},{entity_pos.y:.2f},{entity_pos.z:.2f}"
                hp_text = "n/a" if entity.health is None else f"{entity.health:.0f}"
                level_text = "n/a" if entity.level is None else str(entity.level)
                print(
                    f"{entity.bucket}:{entity.depth} obj=0x{entity.object_address:X} "
                    f"name={entity.name!r} pos={entity_pos_text} hp={hp_text} level={level_text}"
                )

        if snapshot.target is None:
            print("target=n/a")
            return 1

        target = snapshot.target
        entity = target.entity
        target_pos = entity.position
        target_pos_text = "n/a" if target_pos is None else f"{target_pos.x:.3f},{target_pos.y:.3f},{target_pos.z:.3f}"
        hp_text = "n/a" if entity.health is None else f"{entity.health:.0f}"
        level_text = "n/a" if entity.level is None else str(entity.level)
        print(
            f"target=0x{entity.object_address:X} kind={target.kind.value} "
            f"name={entity.name!r} distance={target.distance:.3f} "
            f"pos={target_pos_text} hp={hp_text} level={level_text}"
        )
        print(f"angles yaw_h={target.angles.yaw_h:.6f} pitch_v={target.angles.pitch_v:.6f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
