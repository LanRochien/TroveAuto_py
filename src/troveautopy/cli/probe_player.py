from __future__ import annotations

import argparse
from typing import Sequence

from troveautopy.core.memory import ProcessMemory
from troveautopy.game.offsets import TroveLayout
from troveautopy.game.player import Player
from troveautopy.game.world import World


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Read-only Trove x64 player finder")
    parser.add_argument("--process", default="Trove_x64.exe", help="Process name regex, default: Trove_x64.exe")
    parser.add_argument("--module", default="Trove_x64.exe", help="Main module name, default: Trove_x64.exe")
    parser.add_argument("--limit", type=int, default=None, help="Optional bucket limit; omitted scans the table safely")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    layout = TroveLayout(module_name=args.module)
    with ProcessMemory.by_name(args.process) as mem:
        world = World(mem, layout)
        info = world.hash_list_info()
        print(
            f"owner=0x{info.owner:X} base=0x{info.base:X} "
            f"stride=0x{info.stride:X} count={info.count}"
        )
        snapshot = Player(mem, layout).discover(max_count=args.limit)
        if snapshot is None:
            print("player=n/a")
            return 1

        pos = snapshot.position
        camera = snapshot.camera
        pos_text = "n/a" if pos is None else f"{pos.x:.3f},{pos.y:.3f},{pos.z:.3f}"
        camera_text = "n/a" if camera is None else f"{camera.x:.6f},{camera.y:.6f},{camera.z:.6f}"
        camera_length = "n/a" if snapshot.camera_length is None else f"{snapshot.camera_length:.6f}"
        scale = "n/a" if snapshot.scale is None else f"{snapshot.scale:.3f}"
        health = "n/a" if snapshot.health is None else f"{snapshot.health:.0f}"
        max_health = "n/a" if snapshot.max_health is None else f"{snapshot.max_health:.0f}"
        print(
            f"player_obj=0x{snapshot.object_address:X} "
            f"node=0x{snapshot.node_address:X} "
            f"bucket={snapshot.bucket} depth={snapshot.depth} "
            f"source={snapshot.source or 'n/a'} "
            f"name={snapshot.name!r}"
        )
        if snapshot.local_parent_address:
            print(
                f"local_parent=0x{snapshot.local_parent_address:X} "
                f"local_object_slot=0x{snapshot.local_object_pointer_address:X}"
            )
        print(f"pos={pos_text} scale={scale}")
        print(f"health={health}/{max_health} health_addr=0x{snapshot.health_address:X}")
        print(f"camera={camera_text} camera_len={camera_length}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
