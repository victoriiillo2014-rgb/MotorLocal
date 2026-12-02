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
    hue_a, hue_b = a[0:18], b[0:18]
    hue_norm_a = float(np.linalg.norm(hue_a))
    hue_norm_b = float(np.linalg.norm(hue_b))
    if hue_norm_a <= 1e-12 and hue_norm_b <= 1e-12:
        # En pelo acromático (negro, blanco, gris) el matiz no existe:
        # dos histogramas vacíos representan el mismo estado, no un fallo.
        hue = 1.0
    elif hue_norm_a <= 1e-12 or hue_norm_b <= 1e-12:
        # No equiparar pelo sin matiz con pelo claramente teñido.
        hue = 0.0
    else:
        hue = _cosine(hue_a, hue_b)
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
    """Compara recortes y se abstiene; nunca completa datos mezclando fichas."""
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
        reference_id = reference.get("reference_id")
        if not path or not Path(path).is_file() or not isinstance(attrs, dict):
            continue
        try:
            score = _similarity(selected, _feature_vector(path))
        except LocalExamError:
            unreadable += 1
            continue
        scored.append((score, attrs, reference_id))

    if not scored:
        if unreadable:
            raise LocalExamError(
                "No hay recortes de cabello válidos entre las referencias. "
                "Vuelve a clasificar las referencias y guarda su máscara y recorte."
            )
        raise LocalExamError("No se encontraron referencias de Pelo válidas para comparar.")

    scored.sort(key=lambda item: item[0], reverse=True)
    best_score, best_attrs, best_reference_id = scored[0]
    fields = [
        "Color", "Longitud", "Textura", "Flequillo", "Peinado", "Corte",
        "Recogido", "Coleta", "Trenza", "Moño", "Capas y degradados",
        "Partición", "Peluca o extensión", "Accesorios", "Volumen", "Acabado",
    ]
    unknown = "No identificado"

    if best_score < min_score:
        lines = [
            "EXAMEN LOCAL · NO SE PUEDE IDENTIFICAR CON SEGURIDAD",
            "",
            "No encuentro una referencia de cabello suficientemente parecida. "
            "No voy a adivinar sus características.",
            "No se han generado características por aproximación.",
        ]
        lines.extend(f"• {field}: {unknown}" for field in fields)
        return "\n".join(lines)

    # La ficha más cercana es la única fuente de valores. Las demás solo sirven
    # para detectar contradicciones entre referencias casi igual de próximas;
    # nunca se usan para rellenar campos que falten en la ficha principal.
    close_references = [
        attrs for score, attrs, _reference_id in scored[1:max(2, top_k)]
        if best_score - score < MIN_ATTRIBUTE_MARGIN
    ]
    lines = [
        "EXAMEN LOCAL · RESULTADO CONSERVADOR",
        f"ID_REFERENCIA:{best_reference_id or ''}",
        "",
        "He encontrado una referencia parecida. Solo indico los datos que esa ficha "
        "respalda y que no contradicen otra referencia prácticamente igual de cercana.",
    ]
    for field in fields:
        value = best_attrs.get(field)
        if value is not None:
            value = str(value).strip()
        if not value or value.casefold() in {
            "no especificado", "no especificada", "no identificado", "no identificada"
        }:
            value = unknown
        else:
            conflict = any(
                str(other.get(field, "")).strip()
                and str(other.get(field, "")).strip().casefold() != value.casefold()
                for other in close_references
            )
            if conflict:
                value = unknown
        lines.append(f"• {field}: {value}")

    lines.extend([
        "",
        "Los campos no identificados se dejan sin completar deliberadamente. "
        "No se han combinado características de fichas distintas.",
    ])
    return "\n".join(lines)


def run_local_hair_exam(selected_image: str | Path, references: list[dict]) -> str:
    try:
        return exam_from_references(selected_image, references)
    except LocalExamError:
        raise
    except Exception as exc:
        raise LocalExamError(f"No se pudo completar el examen local: {exc}") from exc
