"""
Movement helpers — convert a detected target's screen offset into
keyboard / mouse movement, resolution-independent.
"""

from __future__ import annotations

import logging
import time
from typing import Tuple

from config import HOTKEYS, MIN_MOVE_DURATION, TARGET_REACH_FRACTION
from core.input_controller import InputController

log = logging.getLogger(__name__)


class MovementController:
    """Translate target positions into discrete movement commands."""

    def __init__(self, inputs: InputController) -> None:
        self.inputs = inputs

    # ------------------------------------------------------------------ #
    def face_point(self, target: Tuple[int, int], frame_shape,
                   window_origin: Tuple[int, int]) -> None:
        """Rotate the camera by moving the mouse horizontally toward target."""
        h, w = frame_shape[:2]
        cx, cy = w // 2, h // 2
        dx = target[0] - cx
        # convert pixel offset to a small mouse move; clamp magnitude
        amount = int(max(-300, min(300, dx)))
        wx, wy = window_origin
        self.inputs.move_mouse(wx + cx + amount, wy + cy, duration=0.05)

    def move_toward(self, target: Tuple[int, int], frame_shape,
                    duration: float = 0.15) -> None:
        """Walk forward toward a target; rotate first if it's off-center."""
        h, w = frame_shape[:2]
        cx, cy = w // 2, h // 2
        dx = target[0] - cx

        if abs(dx) > w * 0.10:
            key = HOTKEYS.move_right if dx > 0 else HOTKEYS.move_left
            self.inputs.press(key, hold=max(MIN_MOVE_DURATION, duration * 0.6))

        self.inputs.press(HOTKEYS.move_forward,
                          hold=max(MIN_MOVE_DURATION, duration))

    def stop(self) -> None:
        for k in (HOTKEYS.move_forward, HOTKEYS.move_back,
                  HOTKEYS.move_left, HOTKEYS.move_right):
            self.inputs.release(k)

    def jump(self) -> None:
        self.inputs.tap(HOTKEYS.jump)

    def backstep(self, duration: float = 0.3) -> None:
        self.inputs.press(HOTKEYS.move_back, hold=duration)

    def strafe_random(self) -> None:
        import random
        key = random.choice((HOTKEYS.move_left, HOTKEYS.move_right))
        self.inputs.press(key, hold=0.25)

    def is_in_range(self, target_center: Tuple[int, int], frame_shape) -> bool:
        h, w = frame_shape[:2]
        cx, cy = w // 2, h // 2
        d2 = (target_center[0] - cx) ** 2 + (target_center[1] - cy) ** 2
        return d2 <= (TARGET_REACH_FRACTION * w) ** 2

    def hold_forward(self, seconds: float) -> None:
        """Hold the forward key for `seconds`, releasing afterwards."""
        self.inputs.hold(HOTKEYS.move_forward)
        try:
            time.sleep(seconds)
        finally:
            self.inputs.release(HOTKEYS.move_forward)
