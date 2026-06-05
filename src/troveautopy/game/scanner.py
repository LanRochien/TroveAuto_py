from __future__ import annotations

from dataclasses import dataclass

from troveautopy.targeting.finder import TargetSnapshot, find_target
from troveautopy.targeting.rules import TargetRules

from .entity import EntitySnapshot
from .offsets import TroveLayout
from .player import Player, PlayerSnapshot
from .world import World


@dataclass(frozen=True)
class WorldScanSnapshot:
    player: PlayerSnapshot
    entities: tuple[EntitySnapshot, ...]
    target: TargetSnapshot | None


class GameScanner:
    """Read-only aggregate scanner for the current Trove world state."""

    def __init__(self, mem, layout: TroveLayout | None = None) -> None:
        self.mem = mem
        self.layout = layout or TroveLayout()
        self.player = Player(mem, self.layout)
        self.world = World(mem, self.layout)

    def scan(
        self,
        max_count: int | None = None,
        rules: TargetRules | None = None,
    ) -> WorldScanSnapshot:
        player = self.player.snapshot(max_count=max_count)
        entities = tuple(self.world.iter_entities(max_count=max_count))
        target = None
        if player.position is not None:
            target = find_target(player.position, entities, rules=rules)
        return WorldScanSnapshot(player=player, entities=entities, target=target)

