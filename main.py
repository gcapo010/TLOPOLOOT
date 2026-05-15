"""
TLOPO Remington farming bot — entry point.

Boots logging, wires together subsystems, and runs the state machine in
a background thread while the overlay holds the main thread (Tk must
run on the main thread).

Usage:
    python main.py            # full run
    python main.py --dry-run  # no inputs sent
    python main.py --debug    # cv2 debug window instead of overlay
    python main.py --no-ui    # headless
"""

from __future__ import annotations

import argparse
import logging
import signal
import sys
import threading
import time
from logging.handlers import RotatingFileHandler
from typing import Optional

from config import LOG_FILE, LOG_LEVEL, OVERLAY
from core.anti_stuck import AntiStuck
from core.combat import CombatController
from core.game_window import GameWindow
from core.input_controller import InputController
from core.loot import LootController
from core.movement import MovementController
from core.navigation import Navigator
from core.state_machine import BotContext, FarmingStateMachine
from core.stats import FarmStats


def setup_logging() -> None:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter(
        "%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    root = logging.getLogger()
    root.setLevel(LOG_LEVEL)
    root.handlers.clear()

    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    root.addHandler(sh)

    fh = RotatingFileHandler(LOG_FILE, maxBytes=2_000_000, backupCount=3,
                             encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="TLOPO Remington farming bot")
    p.add_argument("--dry-run", action="store_true",
                   help="run without sending real inputs (safe for testing)")
    p.add_argument("--debug", action="store_true",
                   help="show cv2 debug window instead of Tk overlay")
    p.add_argument("--no-ui", action="store_true",
                   help="run headless (no overlay/debug window)")
    return p.parse_args()


def run_bot(sm: FarmingStateMachine, stop_event: threading.Event,
            debug_window: bool, ctx: BotContext) -> None:
    """Background loop driving the state machine until stop_event is set."""
    log = logging.getLogger("bot-loop")
    log.info("Bot loop starting")
    if debug_window:
        from ui.debug_window import show_debug
    while not stop_event.is_set():
        try:
            sm.step()
            if debug_window:
                frame = sm.window.grab()
                show_debug(frame, ctx)
        except KeyboardInterrupt:
            break
        except Exception as e:
            log.exception("Unhandled error in bot loop: %s", e)
            time.sleep(1.0)
    log.info("Bot loop exiting")


def main() -> int:
    args = parse_args()
    setup_logging()
    log = logging.getLogger("main")

    window = GameWindow()
    window.locate()
    log.info("Game window rect: %s", window.rect)

    inputs = InputController(dry_run=args.dry_run)
    movement = MovementController(inputs)
    combat = CombatController(inputs)
    navigator = Navigator(inputs, movement)
    loot = LootController(window, inputs, movement)

    stats = FarmStats.load()
    ctx = BotContext()
    anti_stuck = AntiStuck(movement, navigator)

    sm = FarmingStateMachine(
        window=window, inputs=inputs, movement=movement, combat=combat,
        loot=loot, navigator=navigator, anti_stuck=anti_stuck,
        stats=stats, ctx=ctx,
    )

    stop_event = threading.Event()

    def handle_sigint(_sig, _frm):
        log.info("SIGINT received — shutting down")
        stop_event.set()

    signal.signal(signal.SIGINT, handle_sigint)
    try:
        signal.signal(signal.SIGTERM, handle_sigint)
    except (AttributeError, ValueError):
        pass

    show_overlay = OVERLAY.enabled and not args.no_ui and not args.debug
    bot_thread = threading.Thread(
        target=run_bot,
        args=(sm, stop_event, args.debug, ctx),
        name="bot-loop", daemon=True,
    )
    bot_thread.start()

    overlay = None
    try:
        if show_overlay:
            from ui.overlay import DebugOverlay
            overlay = DebugOverlay(window, ctx, stats)
            overlay.start()  # blocks
        else:
            while not stop_event.is_set():
                time.sleep(0.5)
    finally:
        stop_event.set()
        bot_thread.join(timeout=5.0)
        try:
            stats.save()
        except Exception:
            pass
        if overlay is not None:
            overlay.stop()
        window.close()
        log.info("Shutdown complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
