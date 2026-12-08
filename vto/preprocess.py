"""Optional input preprocessing (the 'improved_preprocess' variant).

Hypothesis: the model preserves garment details better when the garment
fills the frame on a clean background, and keeps the person more consistent
when the person photo already has the output aspect ratio.

* garment: crop to the garment's bounding box (background estimated from the
  border colour), then centre it on a white canvas with a small margin.
* person: pad (never crop) to the nearest supported portrait ratio using the
  photo's own border colour, so nothing of the person is cut off.
"""
from __future__ import annotations

import numpy as np
from PIL import Image

SUPPORTED_RATIOS = {
    "1:1": 1.0, "2:3": 2 / 3, "3:2": 3 / 2, "3:4": 3 / 4, "4:3": 4 / 3,
    "4:5": 4 / 5, "5:4": 5 / 4, "9:16": 9 / 16, "16:9": 16 / 9, "21:9": 21 / 9,
}


def nearest_ratio(width: int, height: int) -> str:
    ratio = width / height
    return min(SUPPORTED_RATIOS, key=lambda k: abs(np.log(SUPPORTED_RATIOS[k] / ratio)))


def _border_color(arr: np.ndarray) -> np.ndarray:
    border = np.concatenate([arr[0], arr[-1], arr[:, 0], arr[:, -1]])
    return np.median(border, axis=0)


def crop_garment(img: Image.Image, threshold: float = 28.0, margin: float = 0.06) -> Image.Image:
    arr = np.asarray(img).astype(np.float32)
    bg = _border_color(arr)
    diff = np.sqrt(((arr - bg) ** 2).sum(axis=2))
    mask = diff > threshold
    # ignore isolated noise: require a few foreground pixels per row/column
    rows = np.where(mask.sum(axis=1) > max(2, mask.shape[1] * 0.005))[0]
    cols = np.where(mask.sum(axis=0) > max(2, mask.shape[0] * 0.005))[0]
    if rows.size == 0 or cols.size == 0:
        return img  # nothing detected: leave unchanged
    top, bottom, left, right = rows[0], rows[-1] + 1, cols[0], cols[-1] + 1
    if (bottom - top) * (right - left) > 0.95 * arr.shape[0] * arr.shape[1]:
        return img  # garment already fills the frame (e.g. busy background)
    cropped = img.crop((left, top, right, bottom))
    w, h = cropped.size
    side = int(max(w, h) * (1 + 2 * margin))
    canvas = Image.new("RGB", (side, side), (255, 255, 255))
    canvas.paste(cropped, ((side - w) // 2, (side - h) // 2))
    return canvas


def pad_person(img: Image.Image) -> Image.Image:
    w, h = img.size
    target = SUPPORTED_RATIOS[nearest_ratio(w, h)]
    if abs(w / h - target) < 1e-3:
        return img
    if w / h > target:  # too wide: pad height
        new_w, new_h = w, round(w / target)
    else:  # too tall: pad width
        new_w, new_h = round(h * target), h
    color = tuple(int(c) for c in _border_color(np.asarray(img)))
    canvas = Image.new("RGB", (new_w, new_h), color)
    canvas.paste(img, ((new_w - w) // 2, (new_h - h) // 2))
    return canvas
