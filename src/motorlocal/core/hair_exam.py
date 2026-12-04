from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageOps, ImageFilter

from motorlocal.core.hair_rules import FIELDS, normalize_attributes
from motorlocal.core.face_landmarks import analyze_face_landmarks
from motorlocal.core.hair_structure import describe_hair_mask, structure_similarity


class LocalExamError(RuntimeError):
    """Error legible al realizar el examen local."""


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

    hsv = np.asarray(
        Image.fromarray(np.uint8(np.clip(rgb * 255, 0, 255))).convert("HSV"),
        dtype=np.uint8,
    ).astype(np.float32)
    pixels = hsv[alpha]
    hue, _ = np.histogram(pixels[:, 0], bins=18, range=(0, 256), weights=pixels[:, 1] / 255.0)
    saturation, _ = np.histogram(pixels[:, 1], bins=8, range=(0, 256))
    value, _ = np.histogram(pixels[:, 2], bins=8, range=(0, 256))

    def normalized(hist):
        hist = hist.astype(np.float32)
        total = float(hist.sum())
        return hist / total if total else hist

    hue, saturation, value = map(normalized, (hue, saturation, value))
    gray = rgb[:, :, 0] * 0.299 + rgb[:, :, 1] * 0.587 + rgb[:, :, 2] * 0.114
    gray[~alpha] = 0.5
    gray_image = Image.fromarray(np.uint8(np.clip(gray * 255, 0, 255)))
    spatial = np.asarray(
        gray_image.resize((16, 16), Image.Resampling.LANCZOS), dtype=np.float32
    ).reshape(-1) / 255.0
    edges = np.asarray(gray_image.filter(ImageFilter.FIND_EDGES), dtype=np.float32)
    edge_hist, _ = np.histogram(edges[alpha], bins=8, range=(0, 256))
    visual = np.concatenate((hue, saturation, value, spatial, normalized(edge_hist))).astype(np.float32)
    structure = describe_hair_mask(path)["vector"]
    return np.concatenate((visual, structure)).astype(np.float32)


def _color_similarity(a: np.ndarray, b: np.ndarray) -> float:
    hue_a, hue_b = a[0:18], b[0:18]
    na, nb = float(np.linalg.norm(hue_a)), float(np.linalg.norm(hue_b))
    if na <= 1e-12 and nb <= 1e-12:
        hue = 1.0
    elif na <= 1e-12 or nb <= 1e-12:
        hue = 0.0
    else:
        hue = _cosine(hue_a, hue_b)
    return 0.75 * hue + 0.15 * _cosine(a[18:26], b[18:26]) + 0.10 * _cosine(a[26:34], b[26:34])


def _spatial_similarity(a: np.ndarray, b: np.ndarray) -> float:
    return max(0.0, 1.0 - float(np.mean(np.abs(a[34:290] - b[34:290]))))


def _edge_similarity(a: np.ndarray, b: np.ndarray) -> float:
    return _cosine(a[290:298], b[290:298])


def _structure_similarity(a: np.ndarray, b: np.ndarray) -> float:
    return structure_similarity(a[298:], b[298:])


def _similarity(a: np.ndarray, b: np.ndarray) -> float:
    visual = 0.76 * _color_similarity(a, b) + 0.14 * _spatial_similarity(a, b) + 0.05 * _edge_similarity(a, b)
    return visual + 0.05 * _structure_similarity(a, b)


def _attribute_similarity(field: str, a: np.ndarray, b: np.ndarray) -> float:
    """Puntúa cada característica con las señales visuales más pertinentes."""
    color_fields = {"Color", "Tono fantasía", "Tonos de las mechas", "Color predominante"}
    texture_fields = {"Textura", "Volumen", "Acabado"}
    shape_fields = {
        "Longitud", "Flequillo", "Tipo de flequillo", "Peinado", "Corte",
        "Recogido", "Coleta", "Trenza", "Moño", "Capas y degradados",
        "Tipo de capas y degradados", "Partición", "Dirección de la caída",
        "Ubicación exacta de la caída",
    }
    if field in color_fields:
        return _color_similarity(a, b)
    if field in texture_fields:
        return 0.35 * _spatial_similarity(a, b) + 0.65 * _edge_similarity(a, b)
    if field in shape_fields:
        return (
            0.40 * _spatial_similarity(a, b)
            + 0.15 * _edge_similarity(a, b)
            + 0.45 * _structure_similarity(a, b)
        )
    return _similarity(a, b)


def _known(value) -> bool:
    if value is None:
        return False
    return str(value).strip().casefold() not in {
        "", "no identificado", "no identificada", "no especificado",
        "no especificada", "no determinable", "ninguno", "ninguna",
    }


def exam_from_references(
    selected_image: str | Path,
    references: list[dict],
    top_k: int = 5,
    min_score: float = MIN_MATCH_SCORE,
    face_image_path: str | Path | None = None,
) -> str:
    """Busca por separado la mejor evidencia visual para cada atributo."""
    if not references:
        raise LocalExamError(
            "Todavía no hay fichas de Pelo clasificadas para comparar. "
            "Importa y clasifica algunas fotografías y vuelve a realizar el examen."
        )

    selected = _feature_vector(selected_image)
    prepared = []
    unreadable = 0
    for reference in references:
        path = reference.get("path")
        attrs = reference.get("attributes", {})
        if not path or not Path(path).is_file() or not isinstance(attrs, dict):
            continue
        try:
            vector = _feature_vector(path)
        except LocalExamError:
            unreadable += 1
            continue
        prepared.append((vector, normalize_attributes(attrs), reference.get("reference_id")))

    if not prepared:
        if unreadable:
            raise LocalExamError(
                "No hay recortes de cabello válidos entre las referencias. "
                "Vuelve a clasificar las referencias y guarda su máscara y recorte."
            )
        raise LocalExamError("No se encontraron referencias de Pelo válidas para comparar.")

    lines = [
        "EXAMEN LOCAL · COMPARACIÓN INDEPENDIENTE POR CARACTERÍSTICA",
        "",
        "Cada característica se ha contrastado por separado con todas las referencias "
        "que contienen ese dato. No se ha elegido una única ficha ganadora.",
        "No se han generado características por aproximación cuando falta evidencia suficiente.",
    ]
    identified = 0
    for field in FIELDS:
        candidates = []
        for vector, attrs, reference_id in prepared:
            value = attrs.get(field)
            if _known(value):
                candidates.append((_attribute_similarity(field, selected, vector), str(value).strip(), reference_id))
        candidates.sort(key=lambda item: item[0], reverse=True)
        result = "No identificado"
        if candidates and candidates[0][0] >= min_score:
            best_score, best_value, _ = candidates[0]
            close = [
                value for score, value, _ref in candidates[1:top_k]
                if best_score - score < MIN_ATTRIBUTE_MARGIN
            ]
            if not any(value.casefold() != best_value.casefold() for value in close):
                result = best_value
                identified += 1
        lines.append(f"• {field}: {result}")

    if identified == 0:
        lines[0] = "EXAMEN LOCAL · NO SE PUEDE IDENTIFICAR CON SEGURIDAD"

    lines.extend([
        "",
        f"Características identificadas con referencias independientes: {identified} de {len(FIELDS)}.",
        "Los campos sin evidencia suficiente o con referencias cercanas contradictorias "
        "se dejan como «No identificado».",
    ])
    try:
        structure = describe_hair_mask(selected_image)
        lines.extend(["", "ESTRUCTURA CAPILAR OBSERVABLE · MÁSCARA DEL RECORTE"])
        lines.append(
            f"Distribución de la máscara: {structure['alpha_coverage'] * 100:.1f}% del recorte; "
            f"relación ancho/alto {structure['aspect_ratio']:.2f}."
        )
        bounds = structure["hair_bounds"]
        lines.append(
            "Límites de la selección: "
            f"izquierda {bounds['left_percent']}%, arriba {bounds['top_percent']}%, "
            f"derecha {bounds['right_percent']}%, abajo {bounds['bottom_percent']}%."
        )
        if structure["rectangular_selection"]:
            lines.append(
                "La máscara ocupa prácticamente todo el recorte: parece una selección rectangular. "
                "No aporta un contorno capilar segmentado y no permite inferir trenzas, coletas, moños ni caída."
            )
        else:
            lines.append(
                "La máscara conserva un contorno parcial. Se usa su distribución espacial para comparar "
                "la forma con referencias, pero no se etiqueta automáticamente como trenza, coleta o moño."
            )
    except (OSError, ValueError) as exc:
        lines.extend(["", "ESTRUCTURA CAPILAR: no disponible", str(exc)])

    if face_image_path:
        face = analyze_face_landmarks(face_image_path)
        lines.extend(["", "REFERENCIAS ANATÓMICAS · FOTOGRAFÍA ORIGINAL"])
        lines.append(face.get("message", "No hay información anatómica disponible."))
        if face.get("status") in {"detected", "partial"}:
            for name, region in face.get("regions", {}).items():
                center = region["center"]
                bounds = region["bounds"]
                lines.append(
                    f"  - {name}: centro ({center['x_percent']}%, {center['y_percent']}%); "
                    f"límites x={bounds['left_percent']}–{bounds['right_percent']}%, "
                    f"y={bounds['top_percent']}–{bounds['bottom_percent']}%"
                )
            for name, value in face.get("geometry", {}).items():
                lines.append(f"  - Relación geométrica {name}: {value}")
            for limitation in face.get("interpretation_limits", []):
                lines.append(f"  - Límite: {limitation}")
        else:
            lines.append("No se utilizarán zonas ocultas como si fueran observaciones.")
    return "\n".join(lines)



def exclude_same_source_references(references: list[dict], source_sha256: str | None) -> list[dict]:
    """Evita que el examen use como pista una ficha aprendida de esa misma foto."""
    if not source_sha256:
        return list(references)
    return [
        reference for reference in references
        if reference.get("source_sha256") != source_sha256
    ]

def run_local_hair_exam(
    selected_image: str | Path, references: list[dict],
    face_image_path: str | Path | None = None,
) -> str:
    try:
        return exam_from_references(selected_image, references, face_image_path=face_image_path)
    except LocalExamError:
        raise
    except Exception as exc:
        raise LocalExamError(f"No se pudo completar el examen local: {exc}") from exc
