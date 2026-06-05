from __future__ import annotations

import argparse
from typing import Sequence

from troveautopy.core.memory import ProcessMemory
from troveautopy.game.world import World


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Read-only Trove x64 entity browser")
    parser.add_argument("--process", default="Trove.exe", help="Process name regex, default: Trove.exe")
    parser.add_argument("--module", default="Trove.exe", help="Main module name, default: Trove.exe")
    parser.add_argument("--limit", type=int, default=None, help="Optional bucket limit; omitted scans the table safely")
    parser.add_argument("--prefix", default="", help="Optional name prefix filter, for example npc/")
    parser.add_argument("--debug-pointers", action="store_true", help="Print raw node/object/component pointers")
    parser.add_argument("--debug-limit", type=int, default=40, help="Maximum debug rows to print")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    with ProcessMemory.by_name(args.process) as mem:
        layout_world = World(mem)
        layout_world.layout = layout_world.layout.__class__(module_name=args.module)
        info = layout_world.hash_list_info()
        print(
            f"owner=0x{info.owner:X} base=0x{info.base:X} "
            f"stride=0x{info.stride:X} count={info.count}"
        )
        if args.debug_pointers:
            rows = 0
            for item in layout_world.iter_node_debug(max_count=args.limit):
                print(
                    f"{item.bucket}:{item.depth} "
                    f"slot=0x{item.slot_address:X} node=0x{item.data_node_address:X} "
                    f"raw_next=0x{item.raw_next:X} obj=0x{item.object_address:X} "
                    f"name_owner=0x{item.name_owner:X} name_ptr=0x{item.name_pointer:X} "
                    f"comp=0x{item.component_vector:X} tr=0x{item.transform_component:X} "
                    f"stats=0x{item.stats_component:X} lvl=0x{item.level_component:X}"
                )
                rows += 1
                if rows >= args.debug_limit:
                    break
            return 0
        prefix = args.prefix or None
        entities = layout_world.list_entities(max_count=args.limit, name_prefix=prefix)
        for item in entities:
            pos = item.position
            pos_text = "n/a" if pos is None else f"{pos.x:.2f},{pos.y:.2f},{pos.z:.2f}"
            hp_text = "n/a" if item.health is None else f"{item.health:.0f}"
            scale_text = "n/a" if item.scale is None else f"{item.scale:.3f}"
            level_text = "n/a" if item.level is None else str(item.level)
            print(
                f"{item.bucket}:{item.depth} "
                f"obj=0x{item.object_address:X} "
                f"name={item.name!r} pos={pos_text} "
                f"hp={hp_text} scale={scale_text} level={level_text}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
