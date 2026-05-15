"""
Central configuration for the TLOPO Remington farming bot.

All resolution-independent, tunable values live here. Avoid hardcoding
screen coordinates anywhere else in the codebase — values used by
detection or movement should be expressed as fractions of the captured
game window so the bot can run at any display resolution.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Tuple


# --------------------------------------------------------------------------- #
# Filesystem
# --------------------------------------------------------------------------- #
PROJECT_ROOT: Path = Path(__file__).resolve().parent
LOG_DIR: Path = PROJECT_ROOT / "logs"
TEMPLATE_DIR: Path = PROJECT_ROOT / "vision" / "templates"
MODEL_DIR: Path = PROJECT_ROOT / "vision" / "models"
SCREENSHOT_DIR: Path = LOG_DIR / "screenshots"

STATS_FILE: Path = LOG_DIR / "farm_stats.json"
LEGENDARY_LOG_FILE: Path = LOG_DIR / "legendary_drops.txt"

for _p in (LOG_DIR, TEMPLATE_DIR, MODEL_DIR, SCREENSHOT_DIR):
    _p.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------------------------------- #
# Window / capture
# --------------------------------------------------------------------------- #
GAME_WINDOW_TITLE: str = "The Legend of Pirates Online"
CAPTURE_FPS_TARGET: int = 30
SCREEN_SCALING: float = 1.0  # DPI scale factor if running on HiDPI monitor


# --------------------------------------------------------------------------- #
# Input / hotkeys (configurable to match in-game keybinds)
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Hotkeys:
    move_forward: str = "w"
    move_back: str = "s"
    move_left: str = "a"
    move_right: str = "d"
    jump: str = "space"
    interact: str = "f"
    target_nearest: str = "tab"
    loot_destroy_button_fraction: Tuple[float, float] = (0.34, 0.18)  # trash icon on loot window

    # combat rotation — pressed in order, looping
    attack_abilities: Tuple[str, ...] = ("1", "2", "3", "4")
    primary_attack: str = "1"


HOTKEYS = Hotkeys()


# --------------------------------------------------------------------------- #
# Detection thresholds
# --------------------------------------------------------------------------- #
TARGET_CONFIDENCE: float = 0.78
LOOT_CONFIDENCE: float = 0.75
NAMEPLATE_CONFIDENCE: float = 0.72
BOSS_HEALTHBAR_CONFIDENCE: float = 0.80
OCR_FUZZY_THRESHOLD: int = 78  # rapidfuzz score 0..100


# --------------------------------------------------------------------------- #
# Timings (seconds)
# --------------------------------------------------------------------------- #
COMBAT_TIMEOUT: float = 90.0
STUCK_TIMEOUT: float = 8.0
LOOT_SCAN_TIMEOUT: float = 10.0
RESPAWN_POLL_INTERVAL: float = 1.5
ABILITY_COOLDOWN: float = 0.35


# --------------------------------------------------------------------------- #
# Movement
# --------------------------------------------------------------------------- #
FARMING_RADIUS_PX_FRACTION: float = 0.35  # of window width
TARGET_REACH_FRACTION: float = 0.06       # consider "in range" when this close
MIN_MOVE_DURATION: float = 0.08


# --------------------------------------------------------------------------- #
# Legendary detection
# --------------------------------------------------------------------------- #
PRIORITY_LEGENDARIES: Tuple[str, ...] = (
    "Lost Sword of El Patron",
    "Mercers Pistol",
    "Silver Freeze",
)

# Keywords used for fuzzy matching. Lowercased; spaces/apostrophes ignored
# during comparison (see vision.detection.fuzzy_match_any).
PRIORITY_KEYWORDS: Tuple[str, ...] = (
    "lost sword of el patron",
    "mercers pistol",
    "silver freeze",
)

# HSV ranges used for color filtering rarity labels in the loot window.
# Tune these against in-game screenshots — exposed as configurable values.
LEGENDARY_HSV_LOWER: Tuple[int, int, int] = (20, 120, 160)
LEGENDARY_HSV_UPPER: Tuple[int, int, int] = (38, 255, 255)

RARITY_KEYWORDS: Tuple[str, ...] = ("legendary", "rare", "epic", "famed", "common")


# --------------------------------------------------------------------------- #
# Behavior flags
# --------------------------------------------------------------------------- #
PAUSE_ON_PRIORITY_DROP: bool = False
PLAY_ALERT_SOUND: bool = True
SAVE_SCREENSHOT_ON_LEGENDARY: bool = True
DESTROY_NON_PRIORITY_LOOT: bool = True
ONLY_LOOT_SKULL_CHESTS: bool = True


# --------------------------------------------------------------------------- #
# Overlay
# --------------------------------------------------------------------------- #
@dataclass
class OverlayConfig:
    enabled: bool = True
    update_hz: int = 10
    font_size: int = 12
    show_boxes: bool = True
    show_fps: bool = True
    box_color_enemy: Tuple[int, int, int] = (0, 0, 255)
    box_color_loot: Tuple[int, int, int] = (0, 255, 255)
    box_color_target: Tuple[int, int, int] = (0, 255, 0)


OVERLAY = OverlayConfig()


# --------------------------------------------------------------------------- #
# Logging
# --------------------------------------------------------------------------- #
LOG_LEVEL: str = "INFO"
LOG_FILE: Path = LOG_DIR / "bot.log"


# --------------------------------------------------------------------------- #
# Region templates (filenames inside vision/templates).
# These are referenced by detection modules; the user provides the PNG files.
# --------------------------------------------------------------------------- #
TEMPLATES: Dict[str, str] = {
    "remington_nameplate": "remington_nameplate.png",
    "remington_healthbar": "remington_healthbar.png",
    "skull_chest": "skull_chest.png",
    "loot_window": "loot_window.png",
    "interact_prompt": "interact_prompt.png",
    "trash_icon": "trash_icon.png",
}


# --------------------------------------------------------------------------- #
# YOLO (optional advanced detection)
# --------------------------------------------------------------------------- #
USE_YOLO: bool = False
YOLO_WEIGHTS: Path = MODEL_DIR / "tlopo_remington.pt"
YOLO_CONFIDENCE: float = 0.55
YOLO_CLASSES: List[str] = ["remington", "skull_chest", "loot_window"]
