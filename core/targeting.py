"""
Target selection for Remington-focused farming.

Combines:
  * Nameplate template match
  * Boss healthbar template match
  * Optional YOLO detection
  * Generic enemy detection (HSV red nameplate / model match)

into a single `find_remington()` call returning the best candidate.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import List, Optional

import numpy as np

from config import (
    BOSS_HEALTHBAR_CONFIDENCE,
    NAMEPLATE_CONFIDENCE,
    TARGET_CONFIDENCE,
    TEMPLATES,
    USE_YOLO,
    YOLO_CONFIDENCE,
    YOLO_WEIGHTS,
)
from vision.detection import (
    Detection,
    confidence_score,
    match_template,
    nearest_to,
    yolo_detect,
)

log = logging.getLogger(__name__)


@dataclass
class TargetReport:
    """Aggregated information about the current target candidate."""

    detection: Optional[Detection]
    has_nameplate: bool
    has_healthbar: bool
    aggregated_confidence: float


def find_remington(frame: np.ndarray) -> TargetReport:
    """Locate Remington by combining multiple visual cues."""
    h, w = frame.shape[:2]
    frame_center = (w // 2, h // 2)

    nameplates = match_template(
        frame, TEMPLATES["remington_nameplate"],
        threshold=NAMEPLATE_CONFIDENCE,
        label="remington_nameplate",
    )
    healthbars = match_template(
        frame, TEMPLATES["remington_healthbar"],
        threshold=BOSS_HEALTHBAR_CONFIDENCE,
        label="remington_healthbar",
    )

    yolo_hits: List[Detection] = []
    if USE_YOLO:
        try:
            yolo_hits = [d for d in yolo_detect(frame, YOLO_WEIGHTS, YOLO_CONFIDENCE)
                         if d.label == "remington"]
        except Exception as e:  # pragma: no cover
            log.warning("YOLO detection failed: %s", e)

    candidates = yolo_hits + nameplates
    target = nearest_to(frame_center, candidates)

    score_inputs: List[float] = []
    if nameplates:
        score_inputs.append(max(d.confidence for d in nameplates))
    if healthbars:
        score_inputs.append(max(d.confidence for d in healthbars))
    if yolo_hits:
        score_inputs.append(max(d.confidence for d in yolo_hits))

    return TargetReport(
        detection=target,
        has_nameplate=bool(nameplates),
        has_healthbar=bool(healthbars),
        aggregated_confidence=confidence_score(score_inputs),
    )


def is_target_alive(report: TargetReport) -> bool:
    """Heuristic: Remington is considered alive if his healthbar is visible."""
    return report.has_healthbar


def in_attack_range(report: TargetReport, frame_shape, reach_frac: float) -> bool:
    """Return True when the targeted detection is close to screen center."""
    if report.detection is None:
        return False
    h, w = frame_shape[:2]
    cx, cy = w // 2, h // 2
    tx, ty = report.detection.center
    reach_px = reach_frac * w
    return (tx - cx) ** 2 + (ty - cy) ** 2 <= reach_px ** 2


def is_centered(detection: Detection, frame_shape,
                tolerance_frac: float = 0.05) -> bool:
    h, w = frame_shape[:2]
    cx, cy = w // 2, h // 2
    tx, ty = detection.center
    return abs(tx - cx) < w * tolerance_frac and abs(ty - cy) < h * tolerance_frac
