# TLOPOLOOT — TLOPO Private-Server Farming Bot

> Modular computer-vision automation framework targeting the boss **Remington**
> on a private test server of *The Legend of Pirates Online*. Detects the
> boss, fights him, opens **SKULL Loot Chests**, OCR-scans loot windows, and
> keeps only priority legendaries.
>
> Intended for **private server testing of NPC combat / movement / loot
> systems**.

## Project layout

```
TLOPOLOOT/
├── main.py                  # entrypoint — wires subsystems + overlay
├── config.py                # all tunable values (hotkeys, thresholds, ...)
├── requirements.txt
├── core/
│   ├── game_window.py       # window discovery + MSS capture
│   ├── input_controller.py  # pydirectinput/pyautogui wrapper
│   ├── movement.py          # convert detections -> WASD/mouse
│   ├── combat.py            # ability rotation
│   ├── targeting.py         # Remington detection aggregator
│   ├── loot.py              # chest detection + OCR + trash routine
│   ├── navigation.py        # anchor / patrol stub (waypoints later)
│   ├── anti_stuck.py        # phash-based stuck detection + recovery
│   ├── stats.py             # persistent farm_stats.json
│   └── state_machine.py     # IDLE/SEARCHING/MOVING/COMBAT/LOOTING/STUCK/RESETTING
├── vision/
│   ├── detection.py         # template / HSV / OCR / YOLO helpers
│   ├── templates/           # USER-PROVIDED PNGs (see below)
│   └── models/              # USER-PROVIDED YOLO weights (optional)
├── ui/
│   ├── overlay.py           # Tk always-on-top HUD
│   └── debug_window.py      # cv2 debug view
└── logs/
    ├── bot.log              # rotating log
    ├── farm_stats.json      # persistent stats
    ├── legendary_drops.txt  # one line per legendary
    └── screenshots/         # proof-screenshots of legendary drops
```

## Install

```bash
python -m venv .venv
# Windows:  .\.venv\Scripts\activate
# Linux:    source .venv/bin/activate
pip install -r requirements.txt
```

OCR requires Tesseract OS package:

* Windows: <https://github.com/UB-Mannheim/tesseract/wiki>
* Linux: `sudo apt install tesseract-ocr`

On Windows you may need to set `pytesseract.pytesseract.tesseract_cmd` if the
installer doesn't add it to PATH.

## Run

```bash
python main.py                # full run with overlay
python main.py --dry-run      # mute all inputs (safe to test)
python main.py --debug        # cv2 debug window
python main.py --no-ui        # headless
```

## Configuring keybinds

All hotkeys live in `config.py` under the `Hotkeys` dataclass. They must
match your in-game keybinds:

```python
HOTKEYS = Hotkeys(
    move_forward="w",
    interact="f",
    primary_attack="1",
    attack_abilities=("1", "2", "3", "4"),
    target_nearest="tab",
    loot_destroy_button_fraction=(0.34, 0.18),  # trash icon location
)
```

The loot-window trash icon is expressed as **fractions of the window** so the
bot is resolution independent. Take a screenshot, find the icon center, and
divide by window width/height.

## Templates

Drop PNG crops into `vision/templates/`:

| filename                    | purpose                              |
|-----------------------------|--------------------------------------|
| `remington_nameplate.png`   | Remington's nameplate text/icon      |
| `remington_healthbar.png`   | Boss healthbar edge                  |
| `skull_chest.png`           | SKULL loot chest on the ground       |
| `loot_window.png`           | Loot window border / title bar       |
| `interact_prompt.png`       | "Press F to interact" prompt         |
| `trash_icon.png`            | Trash-can icon on loot window        |

**How to capture**: run the game, press print-screen, crop a tight,
high-contrast region — 60×30 to 200×80 px works well. Save as 24-bit PNG.

## Priority legendaries

Loot is kept if the OCR fuzzy-matches any of:

* The Lost Sword of El Patron
* Mercer's Pistol
* Silver Freeze

Update `PRIORITY_LEGENDARIES` / `PRIORITY_KEYWORDS` in `config.py` to change
this. `OCR_FUZZY_THRESHOLD` (default 78/100) lets you tighten/loosen the
match.

## Statistics

`logs/farm_stats.json` is updated after every kill / chest / legendary:

```json
{
  "remington_kills": 142,
  "skull_chests": 37,
  "legendary_drops": {
    "Lost Sword of El Patron": 1,
    "Mercers Pistol": 0,
    "Silver Freeze": 2
  },
  "runtime_hours": 12.4
}
```

The overlay surfaces kills/hour, skull-chest rate, last legendary, and
total runtime live.

## Debugging guide

1. Always start with `--dry-run` — no inputs sent, just detections.
2. Use `--debug` to see detection boxes in real time.
3. If template matching misses, lower `TARGET_CONFIDENCE` / capture better
   templates / add more scales to `match_template(scales=...)`.
4. OCR misses? Check `pytesseract.image_to_string` directly on a saved
   loot-window capture; tweak the preprocessing in
   `vision/detection.py::ocr_text`.
5. Logs land in `logs/bot.log` (rotated at 2 MB).
6. Stuck detection too aggressive? Raise `STUCK_TIMEOUT`.

## Performance optimization

* Lower capture resolution by restricting captures to sub-regions
  (`GameWindow.grab_region`) for hot paths.
* Avoid running OCR every frame — it's invoked only when a loot window
  is confirmed.
* Disable YOLO unless you have GPU; template matching is enough for the
  Remington loop.
* Cap target FPS in `config.py` (`CAPTURE_FPS_TARGET`).

## Future expansion hooks

* `core/navigation.py` already exposes `Waypoint` and a `waypoints` list.
* `vision/detection.py::yolo_detect` is plug-and-play with custom weights.
* `core/combat.py` can be subclassed per character class.
* Add a `core/inventory.py` for inventory management.
* Add a `core/server_hop.py` for automatic server cycling.

## Safety / responsible use

This is a **private-server test tool**. Do not run on production servers
or in violation of any service's Terms of Service.
