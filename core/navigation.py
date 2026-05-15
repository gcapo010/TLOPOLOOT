"""
Light-weight navigation helpers.

For Remington farming we typically anchor at a spawn area and patrol within
a small radius. This module exposes a minimal "return to anchor" routine
that can be invoked by the state machine when needed; richer waypoint /
minimap pathing is left as a hook for future expansion.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import List, Tuple

from config import FARMING_RADIUS_PX_FRACTION
from core.input_controller import InputController
from core.movement import MovementController

log = logging.getLogger(__name__)


@dataclass
class Waypoint:
    """A waypoint expressed as fractional window coordinates."""

    x_frac: float
    y_frac: float
    label: str = ""


class Navigator:
    """Coarse navigation: anchor pose + patrol stubs."""

    def __init__(self, inputs: InputController, movement: MovementController) -> None:
        self.inputs = inputs
        self.movement = movement
        self.anchor: Tuple[float, float] = (0.5, 0.5)
        self.waypoints: List[Waypoint] = []

    def set_anchor_here(self) -> None:
        """Mark current player location as the farming anchor (no-op stub)."""
        log.info("Anchor set")

    def return_to_anchor(self) -> None:
        """Heuristic: stop, jump, briefly walk forward to reset position."""
        self.movement.stop()
        self.movement.jump()
        time.sleep(0.4)
        self.movement.hold_forward(0.8)

    def patrol_step(self) -> None:
        """Tiny patrol movement to keep the player near the spawn area."""
        self.movement.strafe_random()
        time.sleep(0.2)

    @property
    def farming_radius_frac(self) -> float:
        return FARMING_RADIUS_PX_FRACTION
