"""
Game window discovery and high-speed screen capture.

Uses MSS for fast raw screen grabs. The window is located by title where
possible (Windows via pygetwindow), with a graceful fallback to a primary
monitor capture on platforms that don't expose that API.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np

try:
    import mss
except ImportError as exc:  # pragma: no cover - dependency surface
    raise RuntimeError("mss is required for screen capture") from exc

try:
    import pygetwindow as gw  # type: ignore
    _HAS_GW = True
except Exception:  # pragma: no cover - optional on non-Windows
    _HAS_GW = False

from config import GAME_WINDOW_TITLE

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class WindowRect:
    """Bounding rectangle of the game window in screen coordinates."""

    left: int
    top: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.left + self.width

    @property
    def bottom(self) -> int:
        return self.top + self.height

    @property
    def center(self) -> Tuple[int, int]:
        return self.left + self.width // 2, self.top + self.height // 2

    def to_mss(self) -> dict:
        return {"left": self.left, "top": self.top,
                "width": self.width, "height": self.height}


class GameWindow:
    """Locate and capture frames from the game window."""

    def __init__(self, title: str = GAME_WINDOW_TITLE) -> None:
        self.title = title
        self._rect: Optional[WindowRect] = None
        self._sct = mss.mss()
        self._last_capture_ts: float = 0.0

    # ------------------------------------------------------------------ #
    # Window discovery
    # ------------------------------------------------------------------ #
    def locate(self) -> WindowRect:
        """Find the game window by title; fall back to primary monitor."""
        if _HAS_GW:
            try:
                matches = [w for w in gw.getAllWindows()
                           if self.title.lower() in (w.title or "").lower()]
                if matches:
                    w = matches[0]
                    if w.width <= 0 or w.height <= 0:
                        log.warning("Window '%s' has zero size; minimized?", w.title)
                    self._rect = WindowRect(w.left, w.top, w.width, w.height)
                    return self._rect
            except Exception as e:  # pragma: no cover - platform dependent
                log.warning("pygetwindow lookup failed: %s", e)

        mon = self._sct.monitors[1]
        self._rect = WindowRect(mon["left"], mon["top"], mon["width"], mon["height"])
        log.info("Falling back to primary monitor: %s", self._rect)
        return self._rect

    @property
    def rect(self) -> WindowRect:
        if self._rect is None:
            return self.locate()
        return self._rect

    # ------------------------------------------------------------------ #
    # Capture
    # ------------------------------------------------------------------ #
    def grab(self) -> np.ndarray:
        """Return a BGR numpy array of the current window contents."""
        rect = self.rect
        raw = self._sct.grab(rect.to_mss())
        frame = np.asarray(raw)[:, :, :3]  # drop alpha; BGRA -> BGR
        self._last_capture_ts = time.time()
        return frame

    def grab_region(self, x_frac: float, y_frac: float,
                    w_frac: float, h_frac: float) -> np.ndarray:
        """Grab a sub-region defined as fractions of the window dimensions."""
        rect = self.rect
        region = {
            "left": rect.left + int(rect.width * x_frac),
            "top": rect.top + int(rect.height * y_frac),
            "width": max(1, int(rect.width * w_frac)),
            "height": max(1, int(rect.height * h_frac)),
        }
        raw = self._sct.grab(region)
        return np.asarray(raw)[:, :, :3]

    # ------------------------------------------------------------------ #
    # Coordinate helpers
    # ------------------------------------------------------------------ #
    def to_screen(self, x_frac: float, y_frac: float) -> Tuple[int, int]:
        """Convert fractional window coords to absolute screen coords."""
        rect = self.rect
        return (rect.left + int(rect.width * x_frac),
                rect.top + int(rect.height * y_frac))

    def from_screen(self, x: int, y: int) -> Tuple[float, float]:
        rect = self.rect
        return ((x - rect.left) / rect.width, (y - rect.top) / rect.height)

    def close(self) -> None:
        try:
            self._sct.close()
        except Exception:
            pass
