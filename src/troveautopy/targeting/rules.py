from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Pattern


@dataclass(frozen=True)
class TargetRules:
    max_range: float = 300.0
    boss_level: int = 4
    allow_boss: bool = True
    allow_plant: bool = True
    allow_normal: bool = True
    target_patterns: tuple[str, ...] = field(default_factory=tuple)
    exclude_patterns: tuple[str, ...] = field(default_factory=tuple)

    def compile_targets(self) -> tuple[Pattern[str], ...]:
        return tuple(re.compile(pattern, re.IGNORECASE) for pattern in self.target_patterns)

    def compile_excludes(self) -> tuple[Pattern[str], ...]:
        return tuple(re.compile(pattern, re.IGNORECASE) for pattern in self.exclude_patterns)


@dataclass(frozen=True)
class CompiledTargetRules:
    rules: TargetRules
    targets: tuple[Pattern[str], ...]
    excludes: tuple[Pattern[str], ...]


def compile_rules(rules: TargetRules) -> CompiledTargetRules:
    return CompiledTargetRules(
        rules=rules,
        targets=rules.compile_targets(),
        excludes=rules.compile_excludes(),
    )

