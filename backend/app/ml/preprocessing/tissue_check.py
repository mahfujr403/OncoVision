"""Refuse pictures that do not look like H&E stained tissue, before any model runs.

The models always answer with one of their five classes. For a picture that is
not tissue that answer means nothing, yet it can come with a very high
confidence: a checkerboard once scored 99.80%.

The check measures 16 simple numbers about colour and texture and combines them
with fixed weights (a quadratic logistic regression). The weights are in
`tissue_check_weights.json`. The README, section "Tissue Check", says which
pictures they were fitted on, how often the check is wrong, and what it cannot do.
"""

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from app.core.logging import get_logger
from app.ml.preprocessing.exceptions import NotTissueImageError

logger = get_logger(__name__)

_WEIGHTS_FILE = Path(__file__).with_name("tissue_check_weights.json")
_SIDE = 224

# A picture passes above this score (0 to 1). It is low on purpose: refusing
# real tissue is the worse mistake, because the confidence limits in
# `FinalPredictionBuilder` still follow for a picture that passes wrongly.
_LIMIT = 0.2


def _shrink(grey: np.ndarray, block: int) -> np.ndarray:
    side = _SIDE // block
    return grey.reshape(side, block, side, block).mean(axis=(1, 3))


def measure(picture: Image.Image) -> np.ndarray:
    """Return the 16 numbers, in the order of `names` in the weights file."""
    small = picture.convert("RGB").resize((_SIDE, _SIDE), Image.Resampling.LANCZOS)
    pixels = np.asarray(small, dtype=np.float64) / 255
    red, green, blue = pixels[..., 0], pixels[..., 1], pixels[..., 2]
    brightest = pixels.max(axis=2)
    saturation = (brightest - pixels.min(axis=2)) / np.maximum(brightest, 1e-6)
    grey = pixels.mean(axis=2)

    coloured = saturation > 0.08
    count = max(coloured.sum(), 1)

    # How closely the colours stay together on the colour wheel (1 = one colour).
    hue = np.arctan2(np.sqrt(3) * (green - blue), 2 * red - green - blue)
    weight = saturation * coloured
    together = np.hypot((np.cos(hue) * weight).sum(), (np.sin(hue) * weight).sum())

    # How much detail is lost each time the picture is halved.
    sizes = [grey, _shrink(grey, 2), _shrink(grey, 4), _shrink(grey, 8)]
    detail = [
        np.log(np.abs(fine - np.kron(coarse, np.ones((2, 2)))).mean() + 1e-3)
        for fine, coarse in zip(sizes, sizes[1:])
    ]
    steps = np.abs(np.diff(grey, axis=1))
    tones = np.histogram(grey, 32, (0, 1))[0] / grey.size
    tones = tones[tones > 0]

    return np.array([
        coloured.mean(),
        # Eosin and haematoxylin both leave green as the weakest colour.
        ((green <= np.minimum(red, blue)) & coloured).sum() / count,
        (red - blue)[coloured].mean() if coloured.any() else 0.0,
        ((red > blue) & coloured).sum() / count,
        together / max(weight.sum(), 1e-9),
        saturation.mean(),
        saturation.std(),
        grey.mean(),
        grey.std(),
        *detail,
        (steps > 0.03).mean(),
        _shrink(grey, 32).std(),
        (steps < 0.004).mean(),
        -(tones * np.log(tones)).sum(),
    ])


@lru_cache
def _load_weights() -> dict[str, np.ndarray]:
    stored = json.loads(_WEIGHTS_FILE.read_text(encoding="utf-8"))
    return {key: np.array(stored[key]) for key in ("mean", "spread", "start", "linear", "pairs")}


class TissueCheck:
    """Decides whether a picture looks like stained tissue."""

    limit = _LIMIT

    def __init__(self) -> None:
        # Read here, so that a missing file stops the start and not a visitor's request.
        self._weights = _load_weights()

    def score_of(self, numbers: np.ndarray) -> float:
        """Return a score from 0 (not tissue) to 1 (tissue) for the result of `measure`."""
        weights = self._weights
        scaled = (numbers - weights["mean"]) / weights["spread"]
        total = weights["start"] + scaled @ weights["linear"] + scaled @ weights["pairs"] @ scaled
        return float(1 / (1 + np.exp(-np.clip(total, -50, 50))))

    def require_tissue(self, picture: Image.Image) -> None:
        """Raise `NotTissueImageError` if the picture does not look like stained tissue."""
        score = self.score_of(measure(picture))
        logger.info("Tissue check: score=%.3f limit=%.2f", score, self.limit)
        if score <= self.limit:
            raise NotTissueImageError()
