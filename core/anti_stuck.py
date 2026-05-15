"""
Anti-stuck behaviors.

Detects "stuck" by comparing perceptual hashes of the current frame against
a recent baseline. If the screen has barely changed for `stuck_timeout`
seconds we run a recovery routine (jump, rotate camera, backstep, return
to anchor).
"""

from __future__ import annotations

import logging
import random
import time
from collections import deque
from typing import Deque, Optional

import cv2
import numpy as np

from config import STUCK_TIMEOUT
from core.movement import MovementController
from core.navigation import Navigator

log = logging.getLogger(__name__)


def _phash(frame: np.ndarray, size: int = 16) -> np.ndarray:
    """Tiny perceptual hash for cheap frame-similarity comparison."""
    g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    g = cv2.resize(g, (size, size), interpolation=cv2.INTER_AREA)
    return (g > g.mean()).astype(np.uint8)


class AntiStuck:
    """Track frame movement and trigger recovery when stuck."""

    def __init__(self, movement: MovementController, navigator: Navigator,
                 timeout: float = STUCK_TIMEOUT) -> None:
        self.movement = movement
        self.navigator = navigator
        self.timeout = timeout
        self._history: Deque[tuple[float, np.ndarray]] = deque(maxlen=20)
        self._last_recovery_ts: float = 0.0

    def tick(self, frame: np.ndarray) -> bool:
        """Record a frame; return True if a stuck condition was detected."""
        ts = time.time()
        h = _phash(frame)
        self._history.append((ts, h))
        return self.is_stuck()

    def is_stuck(self) -> bool:
        if len(self._history) < 4:
            return False
        now = time.time()
        old_ts, old_hash = self._history[0]
        if now - old_ts < self.timeout:
            return False
        new_hash = self._history[-1][1]
        diff = int(np.sum(old_hash != new_hash))
        if diff < 8:  # very few bits changed
            log.warning("Stuck detected (hash diff=%d)", diff)
            return True
        return False

    def recover(self) -> None:
        """Run a randomized recovery routine."""
        now = time.time()
        if now - self._last_recovery_ts < 2.0:
            return
        self._last_recovery_ts = now
        log.info("Anti-stuck: running recovery routine")
        actions = [
            self.movement.jump,
            lambda: self.movement.backstep(0.4),
            self.movement.strafe_random,
            self.navigator.return_to_anchor,
        ]
        random.shuffle(actions)
        for action in actions[:3]:
            try:
                action()
            except Exception as e:  # pragma: no cover
                log.warning("recovery step failed: %s", e)
        self._history.clear()
