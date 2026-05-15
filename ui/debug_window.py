"""
Lightweight cv2-based debug window — useful when the Tk overlay is too
heavy or the user wants to inspect the raw detection pipeline frame-by-frame.

Run via `python -m ui.debug_window` (see `main.py --debug` for the integrated
entry point).
"""

from __future__ import annotations

import logging
from typing import Optional

import cv2
import numpy as np

from core.state_machine import BotContext

log = logging.getLogger(__name__)


def render_debug_frame(frame: np.ndarray, ctx: BotContext) -> np.ndarray:
    """Annotate `frame` with detection boxes and HUD text. Returns a copy."""
    out = frame.copy()
    for d in ctx.detections_enemies:
        if d is None:
            continue
        x, y, w, h = d.bbox
        cv2.rectangle(out, (x, y), (x + w, y + h), (0, 0, 255), 2)
        cv2.putText(out, f"{d.label} {d.confidence:.2f}", (x, max(0, y - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1)
    for d in ctx.detections_loot:
        x, y, w, h = d.bbox
        cv2.rectangle(out, (x, y), (x + w, y + h), (0, 255, 255), 2)
        cv2.putText(out, f"{d.label} {d.confidence:.2f}", (x, max(0, y - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
    if ctx.current_target is not None:
        x, y, w, h = ctx.current_target.bbox
        cv2.rectangle(out, (x, y), (x + w, y + h), (0, 255, 0), 3)

    hud = [
        f"state: {ctx.state.value}",
        f"fps:   {ctx.fps:.1f}",
        f"last:  {ctx.last_loot or '-'}",
    ]
    for i, line in enumerate(hud):
        cv2.putText(out, line, (12, 24 + i * 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
    return out


def show_debug(frame: np.ndarray, ctx: BotContext, name: str = "TLOPO Debug") -> None:
    annotated = render_debug_frame(frame, ctx)
    cv2.imshow(name, annotated)
    cv2.waitKey(1)
