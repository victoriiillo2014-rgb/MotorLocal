from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps, ImageFilter


class LocalExamError(RuntimeError):
    """Error legible al realizar el examen local."""


# Umbrales deliberadamente conservadores. Deben ajustarse con un conjunto
# de fotografías reales etiquetadas; nunca se rebajan para forzar resultados.
MIN_MATCH_SCORE = 0.82
MIN_ATTRIBUTE_MARGIN = 0.04


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom <= 1e-12:
        return 0.0
    return float(np.clip(np.dot(a, b) / denom, 0.0, 1.0))


def _feature_vector(path: str | Path) -> np.ndarray:
    """Describe únicamente los píxeles opacos del recorte de cabello."""
    try:
        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source).convert("RGBA")
            image.thumbnail((160, 160), Image.Resampling.LANCZOS)
            rgba = np.asarray(image, dtype=np.uint8)
    except Exception as exc:
        raise LocalExamError(f"No se pudo leer un recorte de cabello: {exc}") from exc

    rgb = rgba[:, :, :3].astype(np.float32) / 255.0
    alpha = rgba[:, :, 3] > 16
    if int(alpha.sum()) < 30:
        raise LocalExamError("El recorte no contiene suficientes píxeles de cabello.")

    # Histogramas HSV calculados solo sobre el cabello enmascarado.
    hsv_image = Image.fromarray(np.uint8(np.clip(rgb * 255, 0, 255))).convert("HSV")
    hsv = np.asarray(hsv_image, dtype=np.uint8).astype(np.float32)
    pixels = hsv[alpha]
    hue, _ = np.histogram(
        pixels[:, 0], bins=18, range=(0, 256),
        weights=pixels[:, 1] / 255.0
    )
    saturation, _ = np.histogram(pixels[:, 1], bins=8, range=(0, 256))
    value, _ = np.histogram(pixels[:, 2], bins=8, range=(0, 256))

    def normalized(hist):
        hist = hist.astype(np.float32)
        total = float(hist.sum())
        return hist / total if total else hist

    hue = normalized(hue)
    saturation = normalized(saturation)
    value = normalized(value)

    # La zona exterior a la máscara se neutraliza para no introducir fondo.
    gray = rgb[:, :, 0] * 0.299 + rgb[:, :, 1] * 0.587 + rgb[:, :, 2] * 0.114
    gray[~alpha] = 0.5
    gray_image = Image.fromarray(np.uint8(np.clip(gray * 255, 0, 255)))
    spatial = np.asarray(
        gray_image.resize((16, 16), Image.Resampling.LANCZOS),
        dtype=np.float32
    ).reshape(-1) / 255.0

    edges = np.asarray(gray_image.filter(ImageFilter.FIND_EDGES), dtype=np.float32)
    edge_hist, _ = np.histogram(edges[alpha], bins=8, range=(0, 256))
    edge_hist = normalized(edge_hist)

    return np.concatenate((hue, saturation, value, spatial, edge_hist)).astype(np.float32)


def _similarity(a: np.ndarray, b: np.ndarray) -> float:
    # El color tiene prioridad. Una forma o luminosidad parecida no debe
    # convertir, por ejemplo, cabello rosa en castaño.
    hue = _cosine(a[0:18], b[0:18])
    saturation = _cosine(a[18:26], b[18:26])
    value = _cosine(a[26:34], b[26:34])
    color_score = 0.75 * hue + 0.15 * saturation + 0.10 * value

    spatial = max(0.0, 1.0 - float(np.mean(np.abs(a[34:290] - b[34:290]))))
    edges = _cosine(a[290:298], b[290:298])
    return 0.80 * color_score + 0.15 * spatial + 0.05 * edges


def exam_from_references(
    selected_image: str | Path,
    references: list[dict],
    top_k: int = 5,
    min_score: float = MIN_MATCH_SCORE,
) -> str:
    """Compara recortes de cabello y se abstiene si no hay evidencia suficiente."""
    if not references:
        raise LocalExamError(
            "Todavía no hay fichas de Pelo clasificadas para comparar. "
            "Importa y clasifica algunas fotografías y vuelve a realizar el examen."
        )

    selected = _feature_vector(selected_image)
    scored = []
    unreadable = 0
    for reference in references:
        path = reference.get("path")
        attrs = reference.get("attributes", {})
        if not path or not Path(path).is_file() or not isinstance(attrs, dict) or not attrs:
            continue
        try:
            score = _similarity(selected, _feature_vector(path))
        except LocalExamError:
            unreadable += 1
            continue
        scored.append((score, attrs))

    if not scored:
        if unreadable:
            raise LocalExamError(
                "No hay recortes de cabello válidos entre las referencias. "
                "Vuelve a clasificar las referencias y guarda su máscara y recorte."
            )
        raise LocalExamError("No se encontraron referencias de Pelo válidas para comparar.")

    scored.sort(key=lambda item: item[0], reverse=True)
    best_score = scored[0][0]
    if best_score < min_score:
        return (
            "EXAMEN LOCAL · SIN COINCIDENCIA FIABLE\n\n"
            "MotorLocal ha comparado el recorte de cabello con las referencias clasificadas, "
            "pero ninguna ha alcanzado el nivel mínimo de similitud.\n\n"
            "Color: No identificado.\n"
            "Longitud: No identificada.\n"
            "Partición: No identificada.\n"
            "Textura: No identificada.\n\n"
            "No se han generado características por aproximación."
        )

    # Solo se acepta un atributo respaldado por referencias que superan el
    # umbral. Si las referencias cercanas discrepan, ese atributo se omite.
    candidates = scored[:max(1, top_k)]
    values_by_key: dict[str, list[tuple[float, str]]] = defaultdict(list)
    for score, attrs in candidates:
        if score < min_score:
            continue
        for key, value in attrs.items():
            value = str(value).strip()
            if value and value.casefold() not in {
                "no especificado", "no especificada", "no identificado", "no identificada"
            }:
                values_by_key[str(key)].append((score, value))

    accepted = []
    for key in sorted(values_by_key):
        ranked = sorted(values_by_key[key], key=lambda item: item[0], reverse=True)
        highest_score, highest_value = ranked[0]
        competing = next(
            (score for score, value in ranked[1:] if value.casefold() != highest_value.casefold()),
            None,
        )
        if competing is not None and highest_score - competing < MIN_ATTRIBUTE_MARGIN:
            continue
        accepted.append((key, highest_value))

    if not accepted:
        return (
            "EXAMEN LOCAL · COINCIDENCIA INSUFICIENTE POR ATRIBUTO\n\n"
            "Se ha encontrado cierta similitud visual, pero las referencias no permiten "
            "determinar características concretas sin ambigüedad.\n\n"
            "Color: No identificado.\n"
            "Longitud: No identificada.\n"
            "Partición: No identificada.\n"
            "Textura: No identificada.\n\n"
            "No se han completado datos por aproximación."
        )

    lines = [
        "EXAMEN LOCAL · CARACTERÍSTICAS RESPALDADAS POR REFERENCIAS",
        "",
        "Se han encontrado referencias con similitud suficiente en los recortes de cabello.",
        "",
    ]
    lines.extend(f"• {key}: {value}" for key, value in accepted)
    lines.extend([
        "",
        "Los atributos dudosos o sin evidencia suficiente se han omitido. "
        "El examen no es una identificación exacta.",
    ])
    return "\n".join(lines)


def run_local_hair_exam(selected_image: str | Path, references: list[dict]) -> str:
    try:
        return exam_from_references(selected_image, references)
    except LocalExamError:
        raise
    except Exception as exc:
        raise LocalExamError(f"No se pudo completar el examen local: {exc}") from exc
