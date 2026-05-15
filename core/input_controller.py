"""
Keyboard / mouse input abstraction.

Uses pydirectinput for game-compatible key events on Windows (works with
DirectX-based games like TLOPO), falling back to pyautogui elsewhere.
All inputs are routed through this layer so they can be muted globally
for dry-run / testing.
"""

from __future__ import annotations

import logging
import time
from typing import Tuple

try:
    import pydirectinput as _pdi  # type: ignore
    _BACKEND = "pydirectinput"
    _pdi.FAILSAFE = False
except Exception:  # pragma: no cover - platform fallback
    _pdi = None
    _BACKEND = "pyautogui"

import pyautogui

pyautogui.FAILSAFE = False

log = logging.getLogger(__name__)


class InputController:
    """Thin wrapper around the active input backend."""

    def __init__(self, dry_run: bool = False) -> None:
        self.dry_run = dry_run
        log.info("InputController backend=%s dry_run=%s", _BACKEND, dry_run)

    # ---------------------------------------------------------------- keys
    def press(self, key: str, hold: float = 0.05) -> None:
        if self.dry_run:
            log.debug("[dry] press %s for %.2fs", key, hold)
            return
        try:
            if _pdi is not None:
                _pdi.keyDown(key)
                time.sleep(hold)
                _pdi.keyUp(key)
            else:
                pyautogui.keyDown(key)
                time.sleep(hold)
                pyautogui.keyUp(key)
        except Exception as e:
            log.exception("press(%s) failed: %s", key, e)

    def tap(self, key: str) -> None:
        self.press(key, hold=0.03)

    def hold(self, key: str) -> None:
        if self.dry_run:
            log.debug("[dry] hold %s", key)
            return
        (_pdi or pyautogui).keyDown(key)

    def release(self, key: str) -> None:
        if self.dry_run:
            log.debug("[dry] release %s", key)
            return
        (_pdi or pyautogui).keyUp(key)

    # --------------------------------------------------------------- mouse
    def move_mouse(self, x: int, y: int, duration: float = 0.05) -> None:
        if self.dry_run:
            log.debug("[dry] move_mouse -> (%d,%d)", x, y)
            return
        try:
            if _pdi is not None:
                _pdi.moveTo(x, y, duration=duration)
            else:
                pyautogui.moveTo(x, y, duration=duration)
        except Exception as e:
            log.exception("move_mouse failed: %s", e)

    def click(self, x: int, y: int, button: str = "left") -> None:
        if self.dry_run:
            log.debug("[dry] click(%s) @ (%d,%d)", button, x, y)
            return
        try:
            if _pdi is not None:
                _pdi.click(x, y, button=button)
            else:
                pyautogui.click(x, y, button=button)
        except Exception as e:
            log.exception("click failed: %s", e)

    def drag(self, start: Tuple[int, int], end: Tuple[int, int],
             duration: float = 0.25) -> None:
        if self.dry_run:
            log.debug("[dry] drag %s -> %s", start, end)
            return
        try:
            pyautogui.moveTo(*start)
            pyautogui.dragTo(*end, duration=duration, button="left")
        except Exception as e:
            log.exception("drag failed: %s", e)
