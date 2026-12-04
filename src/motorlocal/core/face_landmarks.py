"""Submotor facial: anclas anatómicas y geometría observable con MediaPipe.

No identifica personas, no diagnostica y no reconstruye partes ocultas. Las medidas
geométricas son referencias aproximadas en la fotografía original; no son certezas
sobre anatomía que no aparece en la imagen.
"""
from __future__ import annotations

from math import degrees, atan2
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps


# Grupos de índices del Face Landmarker (topología facial de MediaPipe).
_REGIONS = {
    "ojo_izquierdo_imagen": (33, 133, 159, 145, 153, 154, 155, 246),
    "ojo_derecho_imagen": (362, 263, 386, 374, 380, 381, 382, 466),
    "puente_nariz": (6, 168, 197, 195),
    "punta_nariz": (1, 2, 4, 5),
    "ala_nariz_izquierda_imagen": (129, 98, 97),
    "ala_nariz_derecha_imagen": (358, 327, 326),
    "comisura_izquierda_imagen": (61, 146),
    "comisura_derecha_imagen": (291, 375),
    "labio_superior": (0, 13, 37, 267),
    "labio_inferior": (14, 17, 84, 314),
    "menton": (152, 175, 199),
    "frente_central": (10, 151, 9),
    "mejilla_izquierda_imagen": (123, 116, 117),
    "mejilla_derecha_imagen": (352, 345, 346),
    "contorno_izquierdo_imagen": (234, 93, 132, 58),
    "contorno_derecho_imagen": (454, 323, 361, 288),
}

# Índices de apoyo para delimitar el óvalo facial, no el cabello ni el cráneo oculto.
_FACE_OVAL = (10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361,
              288, 397, 365, 379, 378, 400, 377, 152, 148, 176, 149,
              150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103,
              67, 109)


def _model_path() -> Path:
    return Path(__file__).resolve().parents[1] / "assets" / "models" / "face_landmarker.task"


def _valid_point(landmarks, indices: tuple[int, ...]) -> tuple[float, float] | None:
    points = []
    for index in indices:
        if index >= len(landmarks):
            continue
        point = landmarks[index]
        x, y = float(point.x), float(point.y)
        if np.isfinite(x) and np.isfinite(y) and 0.0 <= x <= 1.0 and 0.0 <= y <= 1.0:
            points.append((x, y))
    if not points:
        return None
    return (sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points))


def _region(landmarks, indices: tuple[int, ...]) -> dict | None:
    coords = []
    for index in indices:
        if index >= len(landmarks):
            continue
        point = landmarks[index]
        x, y = float(point.x), float(point.y)
        if np.isfinite(x) and np.isfinite(y) and 0.0 <= x <= 1.0 and 0.0 <= y <= 1.0:
            coords.append((x, y))
    if not coords:
        return None
    xs, ys = [p[0] for p in coords], [p[1] for p in coords]
    return {
        "center": {"x_percent": round(sum(xs) / len(xs) * 100, 2),
                   "y_percent": round(sum(ys) / len(ys) * 100, 2)},
        "bounds": {"left_percent": round(min(xs) * 100, 2),
                   "top_percent": round(min(ys) * 100, 2),
                   "right_percent": round(max(xs) * 100, 2),
                   "bottom_percent": round(max(ys) * 100, 2)},
        "landmark_count": len(coords),
        "coordinate_source": "model_estimate",
        "visibility_status": "not_assessed",
    }


def _point_percent(point: tuple[float, float] | None) -> dict | None:
    if point is None:
        return None
    return {"x_percent": round(point[0] * 100, 2), "y_percent": round(point[1] * 100, 2)}


def _analyze_geometry(regions: dict) -> dict:
    """Calcula relaciones entre anclas presentes; omite medidas si faltan datos."""
    geometry = {}
    left = regions.get("ojo_izquierdo_imagen")
    right = regions.get("ojo_derecho_imagen")
    nose = regions.get("punta_nariz")
    mouth_left = regions.get("comisura_izquierda_imagen")
    mouth_right = regions.get("comisura_derecha_imagen")

    if left and right:
        lx, ly = left["center"]["x_percent"], left["center"]["y_percent"]
        rx, ry = right["center"]["x_percent"], right["center"]["y_percent"]
        eye_distance = float(np.hypot(rx - lx, ry - ly))
        if eye_distance > 0.1:
            geometry["linea_ojos"] = {
                "inclinacion_grados_aproximada": round(degrees(atan2(ry - ly, rx - lx)), 1),
                "distancia_relativa_imagen_percent": round(eye_distance, 2),
            }
            if nose:
                nx = nose["center"]["x_percent"]
                midpoint = (lx + rx) / 2
                geometry["desplazamiento_nariz_respecto_a_eje_ojos"] = {
                    "fraccion_de_distancia_entre_ojos": round((nx - midpoint) / eye_distance, 3),
                    "nota": "Asimetría proyectada orientativa; no equivale por sí sola a un ángulo de giro."
                }

    if mouth_left and mouth_right:
        ml = mouth_left["center"]
        mr = mouth_right["center"]
        geometry["linea_boca"] = {
            "inclinacion_grados_aproximada": round(degrees(atan2(
                mr["y_percent"] - ml["y_percent"],
                mr["x_percent"] - ml["x_percent"])), 1)
        }
    return geometry


def analyze_face_landmarks(image_path: str | Path) -> dict:
    """Devuelve regiones observadas y relaciones geométricas o un motivo de abstención."""
    model_path = _model_path()
    if not model_path.is_file():
        return {"status": "model_missing", "message": "No está instalado el modelo facial local."}
    try:
        import mediapipe as mp
        from mediapipe.tasks import python
        from mediapipe.tasks.python import vision

        with Image.open(image_path) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
            image.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
            rgb = np.asarray(image, dtype=np.uint8)
        options = vision.FaceLandmarkerOptions(
            base_options=python.BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.IMAGE,
            num_faces=5,
            min_face_detection_confidence=0.5,
            min_face_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        with vision.FaceLandmarker.create_from_options(options) as detector:
            result = detector.detect(mp_image)
    except Exception as exc:
        return {"status": "error", "message": f"No se pudo analizar la cara: {exc}"}

    if not result.face_landmarks:
        return {
            "status": "not_detected",
            "message": "No se detectó una cara con fiabilidad. No se estiman rasgos ocultos.",
            "limitations": ["La detección puede fallar con perfiles extremos, oclusiones o caras muy pequeñas."],
        }

    # Elegir la cara con más anclas faciales válidas, sin mezclar personas.
    candidates = []
    for landmarks in result.face_landmarks:
        regions = {name: data for name, indices in _REGIONS.items()
                   if (data := _region(landmarks, indices)) is not None}
        oval = _region(landmarks, _FACE_OVAL)
        candidates.append((len(regions), regions, oval))
    _, regions, oval = max(candidates, key=lambda item: item[0])

    # Compatibilidad con el formato de resultados usado por la interfaz anterior.
    points = {}
    for key, name in (
        ("ojo_1", "ojo_izquierdo_imagen"),
        ("ojo_2", "ojo_derecho_imagen"),
        ("nariz", "punta_nariz"),
        ("boca", "labio_superior"),
        ("contorno_cara", None),
    ):
        if name and name in regions:
            points[key] = regions[name]["center"]
        elif key == "contorno_cara" and oval:
            points[key] = oval["center"]

    estimated = []
    if any(k.startswith("ojo_") for k in regions):
        estimated.append("ojos")
    if "punta_nariz" in regions:
        estimated.append("nariz")
    if "labio_superior" in regions or "labio_inferior" in regions:
        estimated.append("boca")
    if oval:
        estimated.append("óvalo facial")

    geometry = _analyze_geometry(regions)
    return {
        "status": "detected" if len(regions) >= 2 else "partial",
        "message": "Referencias estimadas por el modelo: " + (", ".join(estimated) if estimated else "señales parciales") + ".",
        "image_size": [image.width, image.height],
        "face_count": len(result.face_landmarks),
        "points": points,
        "regions": regions,
        "face_oval": oval,
        "geometry": geometry,
        "landmark_semantics": "model_estimates_not_visibility_detection",
        "interpretation_limits": [
            "Las coordenadas son estimaciones del modelo; no demuestran que cada rasgo o punto sea directamente visible en la fotografía.",
            "Este modelo no permite distinguir de forma fiable entre un punto realmente visible y uno inferido pese a una oclusión.",
            "Las regiones no describen la extensión del cabello ni la parte posterior del cráneo.",
            "Las medidas de orientación son aproximaciones 2D y no deben convertirse en certezas anatómicas.",
            "La ausencia de un punto no significa que el rasgo no exista: puede estar oculto o fuera de plano.",
            "Este modelo no aporta una medida fiable de visibilidad u oclusión por cada rasgo.",
        ],
    }
