"""
Persistent farming statistics.

Stats are loaded from / saved to logs/farm_stats.json. Save is best-effort
and atomic (write-then-rename) so we never corrupt the file on crash.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import time
from dataclasses import dataclass, field, asdict
from typing import Dict, Optional

from config import PRIORITY_LEGENDARIES, STATS_FILE

log = logging.getLogger(__name__)


@dataclass
class FarmStats:
    remington_kills: int = 0
    skull_chests: int = 0
    legendary_drops: Dict[str, int] = field(default_factory=dict)
    runtime_hours: float = 0.0
    last_legendary: Optional[str] = None
    last_legendary_ts: Optional[str] = None

    # ephemeral — not persisted
    _session_start: float = field(default_factory=time.time, repr=False)

    # ------------------------------------------------------------------ #
    @classmethod
    def load(cls) -> "FarmStats":
        s = cls()
        for item in PRIORITY_LEGENDARIES:
            s.legendary_drops.setdefault(item, 0)
        if STATS_FILE.exists():
            try:
                data = json.loads(STATS_FILE.read_text(encoding="utf-8"))
                s.remington_kills = int(data.get("remington_kills", 0))
                s.skull_chests = int(data.get("skull_chests", 0))
                drops = data.get("legendary_drops") or {}
                for k, v in drops.items():
                    s.legendary_drops[k] = int(v)
                s.runtime_hours = float(data.get("runtime_hours", 0.0))
                s.last_legendary = data.get("last_legendary")
                s.last_legendary_ts = data.get("last_legendary_ts")
            except Exception as e:
                log.warning("Failed to load stats: %s", e)
        return s

    def save(self) -> None:
        payload = {
            "remington_kills": self.remington_kills,
            "skull_chests": self.skull_chests,
            "legendary_drops": self.legendary_drops,
            "runtime_hours": round(self.runtime_hours, 3),
            "last_legendary": self.last_legendary,
            "last_legendary_ts": self.last_legendary_ts,
        }
        try:
            STATS_FILE.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=STATS_FILE.parent, suffix=".json")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
            os.replace(tmp, STATS_FILE)
        except Exception as e:  # pragma: no cover
            log.warning("Failed to save stats: %s", e)

    # ------------------------------------------------------------------ #
    # Mutators
    # ------------------------------------------------------------------ #
    def add_kill(self) -> None:
        self.remington_kills += 1

    def add_chest(self) -> None:
        self.skull_chests += 1

    def add_legendary(self, item: str) -> None:
        self.legendary_drops[item] = self.legendary_drops.get(item, 0) + 1
        self.last_legendary = item
        self.last_legendary_ts = time.strftime("%Y-%m-%dT%H:%M:%S")

    def tick_runtime(self) -> None:
        elapsed_hours = (time.time() - self._session_start) / 3600.0
        # Use session-delta to allow runtime accumulation across restarts.
        self.runtime_hours = max(self.runtime_hours, self.runtime_hours + 0.0) + 0.0
        self._delta = elapsed_hours

    # ------------------------------------------------------------------ #
    # Derived
    # ------------------------------------------------------------------ #
    @property
    def session_runtime_hours(self) -> float:
        return (time.time() - self._session_start) / 3600.0

    @property
    def kills_per_hour(self) -> float:
        rt = self.session_runtime_hours
        return self.remington_kills / rt if rt > 0 else 0.0

    @property
    def skull_chest_rate(self) -> float:
        if self.remington_kills == 0:
            return 0.0
        return self.skull_chests / self.remington_kills

    @property
    def total_legendaries(self) -> int:
        return sum(self.legendary_drops.values())

    @property
    def legendary_rate(self) -> float:
        if self.skull_chests == 0:
            return 0.0
        return self.total_legendaries / self.skull_chests

    def snapshot(self) -> Dict[str, object]:
        return {
            "remington_kills": self.remington_kills,
            "skull_chests": self.skull_chests,
            "legendary_drops": dict(self.legendary_drops),
            "last_legendary": self.last_legendary,
            "runtime_hours": round(self.session_runtime_hours, 3),
            "kills_per_hour": round(self.kills_per_hour, 2),
            "skull_chest_rate": round(self.skull_chest_rate, 3),
            "legendary_rate": round(self.legendary_rate, 4),
            "total_legendaries": self.total_legendaries,
        }
