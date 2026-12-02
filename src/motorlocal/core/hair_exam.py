from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps, ImageFilter


class LocalExamError(RuntimeError):
    """Error legible al realizar el examen local."""


def _feature_vector(path: str | Path) -> np.ndarray:
    """Describe color, luminosity and edges locally; no identifiers or file hashes."""
    try:
        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
            image.thumbnail((96, 96), Image.Resampling.LANCZOS)
            rgb = np.asarray(image, dtype=np.float32) / 255.0
    except Exception as exc:
        raise LocalExamError(f"No se pudo leer una fotografía de referencia: {exc}") from exc

    # Color distribution (coarse RGB histogram)
    hist_parts = []
    for channel in range(3):
        hist, _ = np.histogram(rgb[:, :, channel], bins=12, range=(0, 1), density=False)
        hist_parts.extend((hist / max(1, hist.sum())).tolist())

    # Small spatial grayscale map retains coarse shape and hair placement.
    gray = rgb[:, :, 0] * 0.299 + rgb[:, :, 1] * 0.587 + rgb[:, :, 2] * 0.114
    gray_image = Image.fromarray(np.uint8(np.clip(gray * 255, 0, 255)))
    spatial = np.asarray(gray_image.resize((16, 16), Image.Resampling.LANCZOS), dtype=np.float32).reshape(-1) / 255.0

    # Edge density and direction histogram provide a simple texture/cut cue.
    edges = np.asarray(gray_image.filter(ImageFilter.FIND_EDGES), dtype=np.float32)
    edge_hist, _ = np.histogram(edges, bins=8, range=(0, 256))
    edge_hist = edge_hist / max(1, edge_hist.sum())
    vector = np.concatenate((np.asarray(hist_parts, dtype=np.float32), spatial, edge_hist.astype(np.float32)))
    norm = float(np.linalg.norm(vector))
    return vector / norm if norm else vector


def _similarity(a: np.ndarray, b: np.ndarray) -> float:
    # Blend descriptor cosine similarity and normalized spatial distance.
    cosine = float(np.clip(np.dot(a, b), 0.0, 1.0))
    spatial_a, spatial_b = a[36:292], b[36:292]
    spatial_distance = float(np.mean(np.abs(spatial_a - spatial_b)))
    spatial_score = max(0.0, 1.0 - spatial_distance * 2.0)
    return 0.62 * cosine + 0.38 * spatial_score


def exam_from_references(selected_image: str | Path, references: list[dict], top_k: int = 5) -> str:
    """Compare a selected image against classified local references and summarize attributes.

    The function intentionally does not inspect image IDs, names, hashes, or exact-match
    status, and never reports whether the selected photo is already in the library.
    """
    if not references:
        raise LocalExamError(
            "Todavía no hay fichas de Pelo clasificadas para comparar. "
            "Importa y clasifica algunas fotografías y vuelve a realizar el examen."
        )
    selected = _feature_vector(selected_image)
    scored = []
    for reference in references:
        path = reference.get("path")
        attrs = reference.get("attributes", {})
        if not path or not Path(path).is_file() or not isinstance(attrs, dict) or not attrs:
            continue
        try:
            score = _similarity(selected, _feature_vector(path))
        except LocalExamError:
            continue
        scored.append((score, attrs))
    if not scored:
        raise LocalExamError("No se pudieron leer las fotografías clasificadas de la base de datos.")

    scored.sort(key=lambda item: item[0], reverse=True)
    best = scored[:max(1, top_k)]
    # Similar references receive greater weight; normalize to avoid arbitrary score scale.
    weights = [max(0.05, score) ** 4 for score, _ in best]
    totals: dict[str, defaultdict[str, float]] = defaultdict(lambda: defaultdict(float))
    for weight, (_, attrs) in zip(weights, best):
        for key, value in attrs.items():
            value = str(value).strip()
            if value and value.casefold() not in {"no especificado", "no especificada"}:
                totals[str(key)][value] += weight

    lines = [
        "EXAMEN LOCAL · ESTIMACIÓN SEGÚN FICHAS CLASIFICADAS",
        "",
        "MotorLocal comparó la fotografía con las referencias visuales y las características "
        "guardadas en tu base de datos. El resultado es una estimación por similitud, no un "
        "análisis de inteligencia artificial ni una identificación exacta.",
        "",
    ]
    if not totals:
        lines.append("Las referencias encontradas no contienen características suficientes.")
    else:
        for key in sorted(totals):
            ranked = sorted(totals[key].items(), key=lambda item: item[1], reverse=True)
            selected_values = [value for value, _ in ranked[:2]]
            lines.append(f"• {key}: " + " / ".join(selected_values))
    lines.extend([
        "",
        "Nota: la comparación se realiza localmente. El resultado no indica si la fotografía "
        "ya estaba guardada; solo presenta características estimadas a partir de referencias.",
    ])
    return "\n".join(lines)


def run_local_hair_exam(selected_image: str | Path, references: list[dict]) -> str:
    try:
        return exam_from_references(selected_image, references)
    except LocalExamError:
        raise
    except Exception as exc:
        raise LocalExamError(f"No se pudo completar el examen local: {exc}") from exc
