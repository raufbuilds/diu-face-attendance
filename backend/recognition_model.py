"""Runtime loader for the locally trained 5-fold recognition configuration.

The pretrained Facenet512 weights are not modified. This artifact stores:
- a 5-fold-calibrated cosine-distance threshold
- per-student mean embedding centroids derived from registered embeddings
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

MODEL_FILENAME = "trained_recognition_model.json"
MODEL_PATH = Path(__file__).resolve().parent / MODEL_FILENAME

_cached_signature: tuple[int, int] | None = None
_cached_model: dict[str, Any] | None = None


def load_recognition_model() -> dict[str, Any] | None:
    global _cached_signature, _cached_model
    try:
        stat = MODEL_PATH.stat()
        signature = (stat.st_mtime_ns, stat.st_size)
        if _cached_model is not None and _cached_signature == signature:
            return _cached_model
        with MODEL_PATH.open("r", encoding="utf-8") as handle:
            model = json.load(handle)
        if not isinstance(model, dict):
            return None
        _cached_signature = signature
        _cached_model = model
        return model
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return None


def get_calibrated_threshold(environment_fallback: float) -> float:
    model = load_recognition_model()
    if not model:
        return environment_fallback
    threshold = model.get("threshold")
    if isinstance(threshold, (int, float)):
        return float(threshold)
    return environment_fallback


def get_trained_centroid(student_id: str) -> list[float] | None:
    model = load_recognition_model()
    if not model:
        return None
    centroids = model.get("centroids")
    if not isinstance(centroids, dict):
        return None
    centroid = centroids.get(student_id)
    if not isinstance(centroid, list) or not centroid:
        return None
    if not all(isinstance(value, (int, float)) for value in centroid):
        return None
    return [float(value) for value in centroid]
