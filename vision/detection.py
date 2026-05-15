"""
Reusable vision / detection pipeline.

Provides:
  * Template matching with multi-scale search
  * HSV color filtering / mask generation
  * Contour-based blob detection
  * OCR text extraction (pytesseract) with fuzzy matching (rapidfuzz)
  * Optional YOLOv8 inference (ultralytics) for richer object detection
  * Geometric helpers: nearest-target selection, confidence scoring

All functions accept BGR numpy arrays (as returned by the capture layer).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional, Sequence, Tuple

import cv2
import numpy as np

try:
    import pytesseract
    _HAS_OCR = True
except Exception:  # pragma: no cover
    pytesseract = None  # type: ignore
    _HAS_OCR = False

try:
    from rapidfuzz import fuzz
    _HAS_FUZZ = True
except Exception:  # pragma: no cover
    fuzz = None  # type: ignore
    _HAS_FUZZ = False

from config import (
    OCR_FUZZY_THRESHOLD,
    TEMPLATE_DIR,
    TARGET_CONFIDENCE,
)

log = logging.getLogger(__name__)


# --------------------------------------------------------------------------- #
# Data classes
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Detection:
    """A single detected object."""

    label: str
    confidence: float
    bbox: Tuple[int, int, int, int]  # x, y, w, h in source-image pixels

    @property
    def center(self) -> Tuple[int, int]:
        x, y, w, h = self.bbox
        return x + w // 2, y + h // 2

    @property
    def area(self) -> int:
        return self.bbox[2] * self.bbox[3]


# --------------------------------------------------------------------------- #
# Template matching
# --------------------------------------------------------------------------- #
_TEMPLATE_CACHE: dict[str, np.ndarray] = {}


def load_template(name: str) -> Optional[np.ndarray]:
    """Load a template image from vision/templates by filename."""
    if name in _TEMPLATE_CACHE:
        return _TEMPLATE_CACHE[name]
    path = TEMPLATE_DIR / name
    if not path.exists():
        log.debug("template %s missing", path)
        return None
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if img is None:
        log.warning("Failed to read template %s", path)
        return None
    _TEMPLATE_CACHE[name] = img
    return img


def match_template(
    frame: np.ndarray,
    template_name: str,
    threshold: float = TARGET_CONFIDENCE,
    scales: Sequence[float] = (0.85, 1.0, 1.15),
    label: Optional[str] = None,
) -> List[Detection]:
    """Multi-scale template matching. Returns all matches above threshold."""
    tpl = load_template(template_name)
    if tpl is None:
        return []
    gray_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    gray_tpl = cv2.cvtColor(tpl, cv2.COLOR_BGR2GRAY)
    label = label or Path(template_name).stem

    detections: List[Detection] = []
    for scale in scales:
        if scale != 1.0:
            new_w = max(8, int(gray_tpl.shape[1] * scale))
            new_h = max(8, int(gray_tpl.shape[0] * scale))
            tpl_s = cv2.resize(gray_tpl, (new_w, new_h))
        else:
            tpl_s = gray_tpl
        if tpl_s.shape[0] >= gray_frame.shape[0] or tpl_s.shape[1] >= gray_frame.shape[1]:
            continue
        result = cv2.matchTemplate(gray_frame, tpl_s, cv2.TM_CCOEFF_NORMED)
        ys, xs = np.where(result >= threshold)
        for x, y in zip(xs, ys):
            detections.append(Detection(
                label=label,
                confidence=float(result[y, x]),
                bbox=(int(x), int(y), tpl_s.shape[1], tpl_s.shape[0]),
            ))

    return _nms(detections, iou_threshold=0.4)


def _nms(detections: List[Detection], iou_threshold: float) -> List[Detection]:
    """Non-max suppression to dedupe overlapping detections."""
    if not detections:
        return []
    boxes = np.array([d.bbox for d in detections], dtype=np.float32)
    scores = np.array([d.confidence for d in detections], dtype=np.float32)
    x1 = boxes[:, 0]
    y1 = boxes[:, 1]
    x2 = x1 + boxes[:, 2]
    y2 = y1 + boxes[:, 3]
    areas = boxes[:, 2] * boxes[:, 3]
    order = scores.argsort()[::-1]
    kept: List[int] = []
    while order.size > 0:
        i = int(order[0])
        kept.append(i)
        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])
        w = np.maximum(0.0, xx2 - xx1)
        h = np.maximum(0.0, yy2 - yy1)
        inter = w * h
        iou = inter / (areas[i] + areas[order[1:]] - inter + 1e-6)
        order = order[1:][iou <= iou_threshold]
    return [detections[i] for i in kept]


# --------------------------------------------------------------------------- #
# HSV / contour helpers
# --------------------------------------------------------------------------- #
def hsv_mask(frame: np.ndarray,
             lower: Tuple[int, int, int],
             upper: Tuple[int, int, int]) -> np.ndarray:
    """Return a binary mask of pixels inside the given HSV range."""
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    return cv2.inRange(hsv, np.array(lower), np.array(upper))


def find_contours(mask: np.ndarray, min_area: int = 40) -> List[Tuple[int, int, int, int]]:
    """Return bounding boxes of contours larger than `min_area`."""
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes: List[Tuple[int, int, int, int]] = []
    for c in contours:
        if cv2.contourArea(c) < min_area:
            continue
        boxes.append(cv2.boundingRect(c))
    return boxes


# --------------------------------------------------------------------------- #
# OCR
# --------------------------------------------------------------------------- #
def ocr_text(frame: np.ndarray,
             config: str = "--psm 6",
             preprocess: bool = True) -> str:
    """Run OCR on the given image and return raw extracted text."""
    if not _HAS_OCR:
        log.debug("pytesseract not installed; OCR disabled")
        return ""
    img = frame
    if preprocess:
        img = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        img = cv2.resize(img, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
        img = cv2.bilateralFilter(img, 7, 75, 75)
        _, img = cv2.threshold(img, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    try:
        return pytesseract.image_to_string(img, config=config)
    except Exception as e:  # pragma: no cover
        log.warning("OCR failed: %s", e)
        return ""


def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", "", text.lower()).strip()


def fuzzy_match_any(text: str,
                    keywords: Iterable[str],
                    threshold: int = OCR_FUZZY_THRESHOLD) -> Tuple[Optional[str], int]:
    """Return (best_keyword, score) if any keyword fuzzy-matches `text`."""
    if not _HAS_FUZZ:
        # plain substring fallback
        norm = _normalize(text)
        for kw in keywords:
            if _normalize(kw) in norm:
                return kw, 100
        return None, 0

    norm = _normalize(text)
    best_kw: Optional[str] = None
    best_score = 0
    for kw in keywords:
        score = max(
            fuzz.partial_ratio(_normalize(kw), norm),
            fuzz.token_set_ratio(_normalize(kw), norm),
        )
        if score > best_score:
            best_score = score
            best_kw = kw
    if best_score >= threshold:
        return best_kw, int(best_score)
    return None, int(best_score)


# --------------------------------------------------------------------------- #
# Geometry helpers
# --------------------------------------------------------------------------- #
def nearest_to(point: Tuple[int, int],
               detections: Sequence[Detection]) -> Optional[Detection]:
    """Return the detection whose center is closest to `point`."""
    if not detections:
        return None
    px, py = point
    return min(
        detections,
        key=lambda d: (d.center[0] - px) ** 2 + (d.center[1] - py) ** 2,
    )


def confidence_score(values: Sequence[float]) -> float:
    """Weighted-mean confidence score, robust to a single low outlier."""
    if not values:
        return 0.0
    arr = np.asarray(values, dtype=np.float32)
    if arr.size == 1:
        return float(arr[0])
    arr = np.sort(arr)[1:] if arr.size > 2 else arr
    return float(arr.mean())


# --------------------------------------------------------------------------- #
# Optional YOLO inference
# --------------------------------------------------------------------------- #
_YOLO_MODEL = None


def yolo_detect(frame: np.ndarray,
                weights_path: Path,
                confidence: float = 0.5) -> List[Detection]:
    """Run YOLOv8 inference; returns a list of Detection."""
    global _YOLO_MODEL
    try:
        from ultralytics import YOLO  # type: ignore
    except Exception:
        log.debug("ultralytics not installed; YOLO disabled")
        return []
    if not weights_path.exists():
        log.debug("YOLO weights %s missing", weights_path)
        return []
    if _YOLO_MODEL is None:
        _YOLO_MODEL = YOLO(str(weights_path))
    results = _YOLO_MODEL.predict(frame, conf=confidence, verbose=False)
    out: List[Detection] = []
    for r in results:
        for box in r.boxes:
            cls_idx = int(box.cls.item())
            conf = float(box.conf.item())
            x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
            label = r.names.get(cls_idx, str(cls_idx))
            out.append(Detection(label=label, confidence=conf,
                                 bbox=(x1, y1, x2 - x1, y2 - y1)))
    return out
