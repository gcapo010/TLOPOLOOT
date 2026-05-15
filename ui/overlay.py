"""
Always-on-top Tk overlay showing live bot stats and detection boxes.

Kept dependency-light: uses tkinter (stdlib). For performance we redraw at
a fixed `update_hz`, not every captured frame. Detection boxes are drawn
in window-space using the GameWindow rect.
"""

from __future__ import annotations

import logging
import tkinter as tk
from typing import Optional

from config import OVERLAY
from core.game_window import GameWindow
from core.state_machine import BotContext
from core.stats import FarmStats

log = logging.getLogger(__name__)


class DebugOverlay:
    """Translucent overlay drawn over the game window."""

    def __init__(self, window: GameWindow, ctx: BotContext, stats: FarmStats) -> None:
        self.window = window
        self.ctx = ctx
        self.stats = stats

        self.root = tk.Tk()
        self.root.title("TLOPO Farming Bot — Overlay")
        self.root.attributes("-topmost", True)
        try:
            self.root.attributes("-alpha", 0.85)
        except tk.TclError:
            pass

        rect = window.rect
        self.root.geometry(f"{rect.width}x{rect.height}+{rect.left}+{rect.top}")
        self.root.overrideredirect(True)
        self.root.configure(bg="black")
        try:
            self.root.wm_attributes("-transparentcolor", "black")
        except tk.TclError:
            pass

        self.canvas = tk.Canvas(self.root, bg="black", highlightthickness=0,
                                 width=rect.width, height=rect.height)
        self.canvas.pack(fill="both", expand=True)

        self._interval_ms = max(33, 1000 // max(1, OVERLAY.update_hz))
        self._tick_id: Optional[str] = None

    # ------------------------------------------------------------------ #
    def start(self) -> None:
        self._schedule()
        self.root.mainloop()

    def stop(self) -> None:
        try:
            if self._tick_id is not None:
                self.root.after_cancel(self._tick_id)
            self.root.destroy()
        except Exception:
            pass

    # ------------------------------------------------------------------ #
    def _schedule(self) -> None:
        self._tick_id = self.root.after(self._interval_ms, self._redraw)

    def _redraw(self) -> None:
        try:
            self.canvas.delete("all")
            self._draw_text_panel()
            if OVERLAY.show_boxes:
                self._draw_boxes()
        except Exception as e:  # pragma: no cover
            log.warning("overlay redraw failed: %s", e)
        finally:
            self._schedule()

    # ------------------------------------------------------------------ #
    def _draw_text_panel(self) -> None:
        snap = self.stats.snapshot()
        lines = [
            f"State: {self.ctx.state.value}",
            f"FPS: {self.ctx.fps:5.1f}",
            f"Target: {'yes' if self.ctx.current_target else 'no'}",
            "",
            f"Remington kills : {snap['remington_kills']}",
            f"Skull chests    : {snap['skull_chests']}",
            f"Legendaries     : {snap['total_legendaries']}",
            f"Last legendary  : {snap['last_legendary'] or '-'}",
            f"Runtime (h)     : {snap['runtime_hours']:.2f}",
            f"Kills / hour    : {snap['kills_per_hour']:.1f}",
            f"Skull rate      : {snap['skull_chest_rate']:.2f}",
            f"Legendary rate  : {snap['legendary_rate']:.3f}",
        ]
        text = "\n".join(lines)
        self.canvas.create_rectangle(8, 8, 320, 8 + 16 * len(lines) + 8,
                                      fill="#101010", outline="#303030")
        self.canvas.create_text(
            16, 14, anchor="nw", text=text, fill="#e8e8e8",
            font=("Consolas", OVERLAY.font_size),
        )

    def _draw_boxes(self) -> None:
        for d in self.ctx.detections_enemies:
            if d is None:
                continue
            self._rect(d.bbox, OVERLAY.box_color_enemy, f"{d.label} {d.confidence:.2f}")
        for d in self.ctx.detections_loot:
            self._rect(d.bbox, OVERLAY.box_color_loot, f"{d.label} {d.confidence:.2f}")
        if self.ctx.current_target is not None:
            self._rect(self.ctx.current_target.bbox, OVERLAY.box_color_target,
                       "TARGET")

    def _rect(self, bbox, color, label: str) -> None:
        x, y, w, h = bbox
        hex_color = "#%02x%02x%02x" % color
        self.canvas.create_rectangle(x, y, x + w, y + h, outline=hex_color, width=2)
        self.canvas.create_text(x + 4, y + 4, anchor="nw", text=label,
                                  fill=hex_color, font=("Consolas", 10))
