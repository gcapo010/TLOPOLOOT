"""
Finite state machine driving the Remington farming loop.

States
------
IDLE              -> waiting to start; transitions to SEARCHING.
SEARCHING         -> scan frames for Remington's nameplate/healthbar.
MOVING_TO_TARGET  -> walk toward detected Remington until in range.
COMBAT            -> cycle attack abilities while target is alive.
LOOTING           -> after kill, scan for SKULL chests, interact, OCR the
                     loot window, either keep or destroy the loot.
STUCK             -> anti-stuck recovery; returns to SEARCHING.
RESETTING         -> hard reset: stop inputs, return to anchor, re-enter SEARCHING.
"""

from __future__ import annotations

import enum
import logging
import time
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from config import (
    LOOT_SCAN_TIMEOUT,
    PRIORITY_LEGENDARIES,
    RESPAWN_POLL_INTERVAL,
    DESTROY_NON_PRIORITY_LOOT,
)
from core.anti_stuck import AntiStuck
from core.combat import CombatController
from core.game_window import GameWindow
from core.input_controller import InputController
from core.loot import LootController
from core.movement import MovementController
from core.navigation import Navigator
from core.stats import FarmStats
from core.targeting import (
    TargetReport,
    find_remington,
    is_target_alive,
)
from vision.detection import Detection

log = logging.getLogger(__name__)


class BotState(str, enum.Enum):
    IDLE = "IDLE"
    SEARCHING = "SEARCHING"
    MOVING_TO_TARGET = "MOVING_TO_TARGET"
    COMBAT = "COMBAT"
    LOOTING = "LOOTING"
    STUCK = "STUCK"
    RESETTING = "RESETTING"


@dataclass
class BotContext:
    """Mutable view of the bot's runtime state. Shared with the overlay."""

    state: BotState = BotState.IDLE
    fps: float = 0.0
    current_target: Optional[Detection] = None
    last_loot: Optional[str] = None
    last_error: Optional[str] = None
    detections_enemies: list = field(default_factory=list)
    detections_loot: list = field(default_factory=list)


class FarmingStateMachine:
    """Top-level controller wiring all subsystems together."""

    def __init__(
        self,
        window: GameWindow,
        inputs: InputController,
        movement: MovementController,
        combat: CombatController,
        loot: LootController,
        navigator: Navigator,
        anti_stuck: AntiStuck,
        stats: FarmStats,
        ctx: BotContext,
    ) -> None:
        self.window = window
        self.inputs = inputs
        self.movement = movement
        self.combat = combat
        self.loot = loot
        self.navigator = navigator
        self.anti_stuck = anti_stuck
        self.stats = stats
        self.ctx = ctx

        self._last_kill_ts: float = 0.0
        self._loot_attempts: int = 0
        self._last_target_report: Optional[TargetReport] = None
        self._frames: int = 0
        self._fps_t0: float = time.time()

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def transition(self, new_state: BotState) -> None:
        if self.ctx.state == new_state:
            return
        log.info("STATE %s -> %s", self.ctx.state.value, new_state.value)
        self.ctx.state = new_state

    def _update_fps(self) -> None:
        self._frames += 1
        if self._frames % 15 == 0:
            now = time.time()
            self.ctx.fps = 15.0 / max(1e-6, now - self._fps_t0)
            self._fps_t0 = now

    # ------------------------------------------------------------------ #
    # Main step
    # ------------------------------------------------------------------ #
    def step(self) -> None:
        """Run one iteration of the state machine."""
        frame = self.window.grab()
        self._update_fps()

        if self.anti_stuck.tick(frame) and self.ctx.state not in (
            BotState.STUCK, BotState.LOOTING, BotState.RESETTING,
        ):
            self.transition(BotState.STUCK)

        handler = {
            BotState.IDLE: self._tick_idle,
            BotState.SEARCHING: self._tick_searching,
            BotState.MOVING_TO_TARGET: self._tick_moving,
            BotState.COMBAT: self._tick_combat,
            BotState.LOOTING: self._tick_looting,
            BotState.STUCK: self._tick_stuck,
            BotState.RESETTING: self._tick_resetting,
        }[self.ctx.state]

        try:
            handler(frame)
        except Exception as e:
            log.exception("State handler %s failed: %s", self.ctx.state, e)
            self.ctx.last_error = str(e)
            self.transition(BotState.RESETTING)

    # ------------------------------------------------------------------ #
    # State handlers
    # ------------------------------------------------------------------ #
    def _tick_idle(self, frame: np.ndarray) -> None:
        self.transition(BotState.SEARCHING)

    def _tick_searching(self, frame: np.ndarray) -> None:
        report = find_remington(frame)
        self._last_target_report = report
        self.ctx.current_target = report.detection
        self.ctx.detections_enemies = [report.detection] if report.detection else []

        if report.detection and (report.has_nameplate or report.has_healthbar):
            self.combat.target_nearest()
            self.transition(BotState.MOVING_TO_TARGET)
            return

        self.navigator.patrol_step()
        time.sleep(RESPAWN_POLL_INTERVAL)

    def _tick_moving(self, frame: np.ndarray) -> None:
        report = find_remington(frame)
        self._last_target_report = report
        self.ctx.current_target = report.detection

        if not report.detection:
            self.transition(BotState.SEARCHING)
            return
        if self.movement.is_in_range(report.detection.center, frame.shape):
            self.combat.begin()
            self.transition(BotState.COMBAT)
            return
        self.movement.move_toward(report.detection.center, frame.shape)

    def _tick_combat(self, frame: np.ndarray) -> None:
        report = find_remington(frame)
        self._last_target_report = report
        self.ctx.current_target = report.detection

        if not is_target_alive(report):
            # No healthbar visible — assume kill, give one more brief check.
            self.combat.end()
            self._last_kill_ts = time.time()
            self.stats.add_kill()
            self.stats.save()
            self._loot_attempts = 0
            self.transition(BotState.LOOTING)
            return

        if self.combat.timed_out():
            log.warning("Combat timeout — resetting")
            self.transition(BotState.RESETTING)
            return

        # Keep target centered and close
        if report.detection and not self.movement.is_in_range(
                report.detection.center, frame.shape):
            self.movement.move_toward(report.detection.center, frame.shape, duration=0.1)
        self.combat.fire_next_ability()

    def _tick_looting(self, frame: np.ndarray) -> None:
        chests = self.loot.find_skull_chests(frame)
        self.ctx.detections_loot = list(chests)

        if not chests:
            # No more chests visible — done looting; go back to searching.
            if time.time() - self._last_kill_ts > LOOT_SCAN_TIMEOUT:
                log.info("Loot phase finished — back to searching")
                self.transition(BotState.SEARCHING)
            else:
                self.navigator.patrol_step()
            return

        # Take the closest chest.
        h, w = frame.shape[:2]
        cx, cy = w // 2, h // 2
        chest = min(chests, key=lambda d:
                    (d.center[0] - cx) ** 2 + (d.center[1] - cy) ** 2)

        if not self.movement.is_in_range(chest.center, frame.shape):
            self.movement.move_toward(chest.center, frame.shape)
            return

        # Interact and process loot window
        self.loot.interact()
        self._loot_attempts += 1
        if not self.loot.wait_for_loot_window():
            log.info("Loot window did not appear (attempt %d)", self._loot_attempts)
            if self._loot_attempts >= 3:
                self.transition(BotState.SEARCHING)
            return

        result = self.loot.process_loot_window()
        self.stats.add_chest()
        if result.priority_item:
            canonical = next(
                (n for n in PRIORITY_LEGENDARIES
                 if n.lower().replace("'", "") in
                 result.priority_item.lower().replace("'", "")),
                result.priority_item,
            )
            self.stats.add_legendary(canonical)
            self.ctx.last_loot = canonical
            # Looting in-game is automatic via interact; close window to continue.
        elif DESTROY_NON_PRIORITY_LOOT:
            self.loot.destroy_loot()

        self.stats.save()
        # Close loot window in case it's still open
        self.inputs.tap("escape")
        time.sleep(0.3)

    def _tick_stuck(self, frame: np.ndarray) -> None:
        self.anti_stuck.recover()
        self.transition(BotState.SEARCHING)

    def _tick_resetting(self, frame: np.ndarray) -> None:
        self.movement.stop()
        self.combat.end()
        self.inputs.tap("escape")
        self.navigator.return_to_anchor()
        time.sleep(0.5)
        self.transition(BotState.SEARCHING)
