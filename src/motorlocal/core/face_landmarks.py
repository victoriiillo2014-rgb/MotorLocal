"""Detección local de puntos anatómicos faciales con MediaPipe Face Landmarker.

El modelo detecta puntos de referencia; no identifica personas ni infiere rasgos
ocultos. Las coordenadas se expresan como porcentajes de la fotografía original.
"""
from __future__ import annotations

from pathlib import Path
import numpy as np
from PIL import Image, ImageOps

def _model_path() -> Path:
    return Path(__file__).resolve().parents[1] / "assets" / "models" / "face_landmarker.task"

def _valid_point(landmarks, indices: tuple[int, ...]) -> tuple[float, float] | None:
    points = []
    for index in indices:
        if index >= len(landmarks):
            continue
        point = landmarks[index]
        x, y = float(point.x), float(point.y)
        if np.isfinite(x) and np.isfinite(y) and -0.02 <= x <= 1.02 and -0.02 <= y <= 1.02:
            points.append((x, y))
    if not points:
        return None
    return (sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points))

def analyze_face_landmarks(image_path: str | Path) -> dict:
    """Devuelve puntos faciales observados o un motivo explícito de abstención."""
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
            running_mode=vision.RunningMode.IMAGE, num_faces=5,
            min_face_detection_confidence=0.5, min_face_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        with vision.FaceLandmarker.create_from_options(options) as detector:
            result = detector.detect(mp_image)
    except Exception as exc:
        return {"status": "error", "message": f"No se pudo analizar la cara: {exc}"}
    if not result.face_landmarks:
        return {"status": "not_detected", "message": "No se detectó una cara con fiabilidad. No se estiman rasgos ocultos."}
    faces = []
    for landmarks in result.face_landmarks:
        points = {
            "ojo_1": _valid_point(landmarks, (33, 133, 159, 145)),
            "ojo_2": _valid_point(landmarks, (362, 263, 386, 374)),
            "nariz": _valid_point(landmarks, (1, 4, 5, 6, 195)),
            "boca": _valid_point(landmarks, (13, 14, 61, 291)),
            "contorno_cara": _valid_point(landmarks, (10, 152, 234, 454)),
        }
        faces.append({k: v for k, v in points.items() if v is not None})
    selected = max(faces, key=len)
    if not selected:
        return {"status": "partial", "message": "Se encontró una cara, pero no hubo puntos anatómicos suficientes."}
    width, height = image.size
    output = {k: {"x_percent": round(v[0] * 100, 1), "y_percent": round(v[1] * 100, 1)} for k, v in selected.items()}
    groups = []
    if "ojo_1" in output and "ojo_2" in output: groups.append("ojos")
    elif "ojo_1" in output or "ojo_2" in output: groups.append("un ojo")
    if "nariz" in output: groups.append("nariz")
    if "boca" in output: groups.append("boca")
    if "contorno_cara" in output: groups.append("contorno facial")
    return {"status": "detected", "message": "Señales visibles: " + ", ".join(groups) + ".",
            "image_size": [width, height], "points": output, "face_count": len(result.face_landmarks)}