from __future__ import annotations

import base64
import io
import json
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image, ImageOps


DEFAULT_MODEL = "gpt-6.2-sol"
HAIR_EXAM_PROMPT = (
    "Eres un examinador visual especializado en peluquería y análisis de cabello. "
    "Analiza únicamente el cabello visible en la fotografía que acompaña este mensaje. "
    "Describe en español, de forma organizada: color base y reflejos, longitud visible, "
    "textura (liso/ondulado/rizado/afro si es visible), volumen aparente, corte, capas o "
    "degradados, flequillo, raya, peinado/recogido y accesorios capilares. "
    "Separa lo observado de lo incierto. Si una característica no se ve claramente, "
    "indica 'no se puede determinar con esta imagen' en lugar de adivinar. "
    "No identifiques a la persona ni infieras datos personales. No consultes ni presupongas "
    "una biblioteca, fichas previas o imágenes anteriores: responde solo basándote en "
    "esta única imagen. Termina con un breve resumen del peinado."
)


class VisionExamError(RuntimeError):
    """Error legible al analizar una fotografía con un servicio de visión."""


def image_to_data_url(image_path: str | Path, max_side: int = 1600) -> str:
    """Prepara la imagen seleccionada; no abre ni consulta la biblioteca de MotorLocal."""
    path = Path(image_path)
    try:
        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
            image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
            buffer = io.BytesIO()
            image.save(buffer, format="JPEG", quality=88, optimize=True)
    except Exception as exc:
        raise VisionExamError(f"No se pudo preparar la fotografía: {exc}") from exc
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return "data:image/jpeg;base64," + encoded


def build_request_payload(model: str, image_data_url: str) -> dict:
    """Payload de una sola imagen; no contiene historial ni referencias a la biblioteca."""
    return {
        "model": model.strip() or DEFAULT_MODEL,
        "store": False,
        "max_output_tokens": 900,
        "input": [
            {
                "role": "user",
                "content": [
                    {"type": "input_text", "text": HAIR_EXAM_PROMPT},
                    {"type": "input_image", "detail": "high", "image_url": image_data_url},
                ],
            }
        ],
    }


def extract_response_text(response: dict) -> str:
    direct = response.get("output_text")
    if isinstance(direct, str) and direct.strip():
        return direct.strip()
    parts: list[str] = []
    for item in response.get("output", []):
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        for content in item.get("content", []):
            if isinstance(content, dict) and content.get("type") in {"output_text", "text"}:
                text = content.get("text")
                if isinstance(text, str) and text.strip():
                    parts.append(text.strip())
    return "\n\n".join(parts).strip()


def analyze_hair_image(image_path: str | Path, api_key: str, model: str = DEFAULT_MODEL) -> str:
    if not api_key or not api_key.strip():
        raise VisionExamError("Falta configurar la clave de OpenAI API.")
    data_url = image_to_data_url(image_path)
    payload = build_request_payload(model, data_url)
    request = urllib.request.Request(
        "https://api.openai.com/v1/responses",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": "Bearer " + api_key.strip(),
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            detail = exc.read().decode("utf-8", errors="replace")
            parsed = json.loads(detail)
            message = parsed.get("error", {}).get("message", detail)
        except Exception:
            message = str(exc)
        raise VisionExamError(f"El servicio de visión devolvió un error: {message}") from exc
    except urllib.error.URLError as exc:
        raise VisionExamError(f"No se pudo conectar con el servicio de visión: {exc.reason}") from exc
    except TimeoutError as exc:
        raise VisionExamError("El análisis tardó demasiado y se agotó el tiempo de espera.") from exc
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise VisionExamError("El servicio devolvió una respuesta que no se pudo leer.") from exc

    text = extract_response_text(result)
    if not text:
        raise VisionExamError("El modelo no devolvió una descripción legible.")
    return text
