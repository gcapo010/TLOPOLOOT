"""
Combat automation — cycles through configured abilities while a target is alive.
"""

from __future__ import annotations

import logging
import time
from typing import Iterator

from config import ABILITY_COOLDOWN, COMBAT_TIMEOUT, HOTKEYS
from core.input_controller import InputController

log = logging.getLogger(__name__)


class CombatController:
    """Drive the attack rotation."""

    def __init__(self, inputs: InputController) -> None:
        self.inputs = inputs
        self._rotation = self._build_rotation()
        self._engaged_at: float = 0.0

    def _build_rotation(self) -> Iterator[str]:
        keys = HOTKEYS.attack_abilities or (HOTKEYS.primary_attack,)
        i = 0
        while True:
            yield keys[i % len(keys)]
            i += 1

    # ------------------------------------------------------------------ #
    def begin(self) -> None:
        self._engaged_at = time.time()
        log.info("Combat begin")

    def end(self) -> None:
        log.info("Combat end after %.1fs", time.time() - self._engaged_at)
        self._engaged_at = 0.0

    def timed_out(self) -> bool:
        return (self._engaged_at > 0.0
                and time.time() - self._engaged_at > COMBAT_TIMEOUT)

    def fire_next_ability(self) -> str:
        key = next(self._rotation)
        self.inputs.tap(key)
        time.sleep(ABILITY_COOLDOWN)
        return key

    def target_nearest(self) -> None:
        """Press the in-game tab/target-nearest hotkey."""
        self.inputs.tap(HOTKEYS.target_nearest)
