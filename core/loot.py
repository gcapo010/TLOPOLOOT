"""
Loot detection and handling.

Pipeline:
  1. Detect SKULL Loot Chests on the ground via template matching.
  2. Move to the chest and interact.
  3. Wait for the loot window to appear.
  4. OCR the loot window contents; fuzzy-match against priority legendaries.
  5. If a priority item is detected -> loot it (auto by game on interact),
     screenshot, log, alert.
     Otherwise -> click the trash icon to destroy the loot and close window.

The loot window region is expressed as a fraction of the game window so it
remains resolution independent.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

import cv2
import numpy as np

from config import (
    HOTKEYS,
    LEGENDARY_LOG_FILE,
    LOOT_CONFIDENCE,
    LOOT_SCAN_TIMEOUT,
    ONLY_LOOT_SKULL_CHESTS,
    PAUSE_ON_PRIORITY_DROP,
    PLAY_ALERT_SOUND,
    PRIORITY_KEYWORDS,
    PRIORITY_LEGENDARIES,
    SAVE_SCREENSHOT_ON_LEGENDARY,
    SCREENSHOT_DIR,
    TEMPLATES,
)
from core.game_window import GameWindow
from core.input_controller import InputController
from core.movement import MovementController
from vision.detection import (
    Detection,
    fuzzy_match_any,
    match_template,
    ocr_text,
)

log = logging.getLogger(__name__)


# Region of the screen where the loot window appears (fractions of window).
# Tune per UI layout. Default: roughly centered card on left half.
LOOT_WINDOW_REGION: Tuple[float, float, float, float] = (0.25, 0.10, 0.40, 0.65)


@dataclass
class LootResult:
    """Outcome of processing a single loot window."""

    items_text: str
    priority_item: Optional[str]
    score: int
    screenshot: Optional[Path]


class LootController:
    """Find, open, and process loot drops."""

    def __init__(self,
                 window: GameWindow,
                 inputs: InputController,
                 movement: MovementController) -> None:
        self.window = window
        self.inputs = inputs
        self.movement = movement

    # ------------------------------------------------------------------ #
    # Chest discovery
    # ------------------------------------------------------------------ #
    def find_skull_chests(self, frame: np.ndarray) -> List[Detection]:
        chests = match_template(
            frame, TEMPLATES["skull_chest"],
            threshold=LOOT_CONFIDENCE,
            label="skull_chest",
        )
        if ONLY_LOOT_SKULL_CHESTS:
            return chests
        # Future expansion: also detect generic chests.
        return chests

    # ------------------------------------------------------------------ #
    # Loot window
    # ------------------------------------------------------------------ #
    def wait_for_loot_window(self, timeout: float = LOOT_SCAN_TIMEOUT) -> bool:
        """Poll for the loot window to appear within `timeout` seconds."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            frame = self.window.grab()
            hits = match_template(
                frame, TEMPLATES["loot_window"],
                threshold=LOOT_CONFIDENCE,
                label="loot_window",
            )
            if hits:
                return True
            time.sleep(0.25)
        return False

    def capture_loot_window(self) -> np.ndarray:
        x, y, w, h = LOOT_WINDOW_REGION
        return self.window.grab_region(x, y, w, h)

    # ------------------------------------------------------------------ #
    # Processing
    # ------------------------------------------------------------------ #
    def process_loot_window(self) -> LootResult:
        """OCR the loot window and check for priority legendaries."""
        img = self.capture_loot_window()
        text = ocr_text(img, config="--psm 6")
        log.debug("Loot OCR:\n%s", text)
        keyword, score = fuzzy_match_any(text, PRIORITY_KEYWORDS)
        priority = None
        if keyword:
            for canonical in PRIORITY_LEGENDARIES:
                if keyword.lower().replace("'", "") in canonical.lower().replace("'", ""):
                    priority = canonical
                    break
            priority = priority or keyword

        screenshot_path: Optional[Path] = None
        if priority and SAVE_SCREENSHOT_ON_LEGENDARY:
            screenshot_path = self._save_screenshot(img, priority)

        if priority:
            self._log_legendary(priority, screenshot_path)
            if PLAY_ALERT_SOUND:
                _alert()
            if PAUSE_ON_PRIORITY_DROP:
                log.warning("PAUSE_ON_PRIORITY_DROP enabled — sleeping for manual review")
                time.sleep(20)

        return LootResult(
            items_text=text,
            priority_item=priority,
            score=score,
            screenshot=screenshot_path,
        )

    def destroy_loot(self) -> None:
        """Click the trash-can icon to destroy non-priority loot."""
        fx, fy = HOTKEYS.loot_destroy_button_fraction
        sx, sy = self.window.to_screen(fx, fy)
        log.info("Destroying loot via trash icon @ (%d,%d)", sx, sy)
        self.inputs.click(sx, sy)
        time.sleep(0.4)
        # confirm dialog — press enter / yes; harmless if absent
        self.inputs.tap("enter")
        time.sleep(0.3)

    def interact(self) -> None:
        self.inputs.tap(HOTKEYS.interact)

    # ------------------------------------------------------------------ #
    def _save_screenshot(self, img: np.ndarray, label: str) -> Path:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe = "".join(c if c.isalnum() else "_" for c in label)
        path = SCREENSHOT_DIR / f"{ts}_{safe}.png"
        try:
            cv2.imwrite(str(path), img)
        except Exception as e:  # pragma: no cover
            log.warning("Screenshot save failed: %s", e)
        return path

    def _log_legendary(self, item: str, screenshot: Optional[Path]) -> None:
        ts = datetime.now().isoformat(timespec="seconds")
        line = f"{ts}\t{item}\tscreenshot={screenshot or '-'}\n"
        try:
            with LEGENDARY_LOG_FILE.open("a", encoding="utf-8") as f:
                f.write(line)
        except Exception as e:  # pragma: no cover
            log.warning("Legendary log write failed: %s", e)
        log.info("LEGENDARY DROP: %s", item)


# --------------------------------------------------------------------------- #
def _alert() -> None:
    """Best-effort audible alert; never raises."""
    try:
        import sys
        if sys.platform.startswith("win"):
            import winsound  # type: ignore
            winsound.Beep(880, 250)
            winsound.Beep(1320, 250)
        else:
            print("\a", end="", flush=True)
    except Exception:
        pass
