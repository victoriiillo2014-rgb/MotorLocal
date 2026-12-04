"""Descriptores geométricos de la máscara de cabello, sin inferir peinados.

La máscara procede del recorte que delimita la persona usuaria. Este módulo mide
la forma visible del recorte; no decide por sí solo si es una trenza, coleta o moño.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

GRID_SIZE = 12
ROW_BINS = 12
COL_BINS = 12
CENTERLINE_BINS = 8
STRUCTURE_FEATURE_SIZE = (
    GRID_SIZE * GRID_SIZE + ROW_BINS + COL_BINS + CENTERLINE_BINS + 4
)


def _resize_mask(mask: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    image = Image.fromarray(np.uint8(mask) * 255, mode="L")
    return np.asarray(
        image.resize(size, Image.Resampling.BOX), dtype=np.float32
    ) / 255.0


def describe_hair_mask(image_path: str | Path) -> dict:
    """Extrae distribución espacial y calidad de la máscara alfa del recorte."""
    with Image.open(image_path) as source:
        image = ImageOps.exif_transpose(source).convert("RGBA")
        alpha = np.asarray(image.getchannel("A"), dtype=np.uint8)

    mask = alpha > 16
    height, width = mask.shape
    total = int(mask.sum())
    if total < 30:
        raise ValueError("La máscara de cabello contiene muy pocos píxeles.")

    ys, xs = np.where(mask)
    left, right = int(xs.min()), int(xs.max()) + 1
    top, bottom = int(ys.min()), int(ys.max()) + 1
    cropped = mask[top:bottom, left:right]
    crop_h, crop_w = cropped.shape

    grid = _resize_mask(cropped, (GRID_SIZE, GRID_SIZE)).reshape(-1)
    row_profile = _resize_mask(cropped, (1, ROW_BINS)).reshape(-1)
    col_profile = _resize_mask(cropped, (COL_BINS, 1)).reshape(-1)

    centerline = []
    for index in range(CENTERLINE_BINS):
        start = int(index * crop_h / CENTERLINE_BINS)
        end = max(start + 1, int((index + 1) * crop_h / CENTERLINE_BINS))
        band_y, band_x = np.where(cropped[start:end])
        if len(band_x):
            centerline.append(float(band_x.mean() / max(1, crop_w - 1)))
        else:
            centerline.append(0.5)

    coverage = total / float(width * height)
    aspect = crop_w / float(max(1, crop_h))
    horizontal_extent = crop_w / float(max(1, width))
    vertical_extent = crop_h / float(max(1, height))
    metrics = np.asarray([
        min(1.0, coverage),
        min(1.0, aspect / 2.0),
        min(1.0, horizontal_extent),
        min(1.0, vertical_extent),
    ], dtype=np.float32)
    vector = np.concatenate((
        grid.astype(np.float32),
        row_profile.astype(np.float32),
        col_profile.astype(np.float32),
        np.asarray(centerline, dtype=np.float32),
        metrics,
    ))
    rectangular_selection = coverage >= 0.985
    return {
        "vector": vector,
        "alpha_coverage": round(coverage, 4),
        "aspect_ratio": round(aspect, 3),
        "horizontal_extent": round(horizontal_extent, 3),
        "vertical_extent": round(vertical_extent, 3),
        "rectangular_selection": rectangular_selection,
        "mask_size": [width, height],
        "hair_bounds": {
            "left_percent": round(left / width * 100, 1),
            "top_percent": round(top / height * 100, 1),
            "right_percent": round(right / width * 100, 1),
            "bottom_percent": round(bottom / height * 100, 1),
        },
    }


def structure_similarity(first: np.ndarray, second: np.ndarray) -> float:
    """Similitud de distribución de máscara; no equivale a reconocer un peinado."""
    if first.shape != second.shape or first.size != STRUCTURE_FEATURE_SIZE:
        return 0.0
    return max(0.0, 1.0 - float(np.mean(np.abs(first - second))))
