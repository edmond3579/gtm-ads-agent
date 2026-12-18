"""Fictional sample products for demos."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from .schemas import ProductInput

SAMPLES_PATH = Path(__file__).parent / "data" / "sample_products.json"


@lru_cache(maxsize=1)
def _raw() -> list[dict]:
    return json.loads(SAMPLES_PATH.read_text(encoding="utf-8"))


def sample_labels() -> dict[str, str]:
    return {s["sample_id"]: s["label"] for s in _raw()}


def load_sample(sample_id: str) -> ProductInput:
    for s in _raw():
        if s["sample_id"] == sample_id:
            return ProductInput(**{k: v for k, v in s.items() if k != "label"})
    raise KeyError(sample_id)
