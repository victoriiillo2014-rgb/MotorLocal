"""Preparación e importación sencilla de análisis externos para el aprendizaje de Pelo."""

from __future__ import annotations

import json
import re
import shutil
import unicodedata
from datetime import datetime
from pathlib import Path

from motorlocal.core.hair_rules import FALL_LOCATION_OPTIONS, PARENT_OPTIONS, normalize_attributes
from motorlocal.core.catalog_loader import load_catalog


CATALOG_FILES = {
    "Color": "colores.json",
    "Tono fantasía": "tonos_fantasia.json",
    "Tonos de las mechas": "colores_mechas.json",
    "Color predominante": "colores_predominantes.json",
    "Longitud": "longitudes.json",
    "Textura": "texturas.json",
    "Tipo de flequillo": "flequillos.json",
    "Peinado": "peinados.json",
    "Recogido": "recogidos.json",
    "Coleta": "coletas.json",
    "Trenza": "trenzas.json",
    "Moño": "monos.json",
    "Tipo de capas y degradados": "capas_y_degradados.json",
    "Partición": "particiones.json",
    "Peluca o extensión": "pelucas_y_extensiones.json",
    "Tipo de accesorio": "accesorios.json",
}
FIELD_ALIASES = {
    "Color": ("color", "tono"),
    "Tono fantasía": ("tono fantasía", "tono de fantasía", "tonalidad fantasía"),
    "Tonos de las mechas": ("tonos de las mechas", "colores de las mechas", "mechas"),
    "Color predominante": ("color predominante", "tono predominante", "color principal"),
    "Longitud": ("longitud", "largo", "largura"),
    "Textura": ("textura",),
    "Tipo de flequillo": ("flequillo", "tipo de flequillo"),
    "Peinado": ("peinado", "estilo"),
    "Recogido": ("recogido",),
    "Coleta": ("coleta", "coletas"),
    "Trenza": ("trenza", "trenzas"),
    "Moño": ("moño", "monos"),
    "Tipo de capas y degradados": ("capas", "degradado", "capas y degradados"),
    "Partición": ("partición", "particion", "raya"),
    "Peluca o extensión": ("peluca", "extensión", "extension", "postizo"),
    "Tipo de accesorio": ("accesorio", "accesorios"),
    "Volumen": ("volumen",),
    "Acabado": ("acabado",),
    "Dirección de la caída": ("dirección de la caída", "direccion de la caida", "disposición del cabello", "disposicion del cabello", "caída del cabello", "caida del cabello", "lado de caída (imagen)", "lado de caida (imagen)", "lado de caída", "lado de caida"),
    "Ubicación exacta de la caída": ("ubicación exacta de la caída", "ubicacion exacta de la caida", "dónde cae el cabello", "donde cae el cabello"),
}


def _fold(value: str) -> str:
    value = unicodedata.normalize("NFKD", str(value or "").casefold())
    return "".join(char for char in value if not unicodedata.combining(char))


def load_learning_catalogs(catalog_dir: Path) -> dict[str, list[str]]:
    catalogs = {}
    for field, filename in CATALOG_FILES.items():
        catalog = load_catalog(catalog_dir / filename)
        catalogs[field] = [item["label"] for item in catalog["items"]]
    catalogs.update(PARENT_OPTIONS)
    catalogs["Ubicación exacta de la caída"] = list(FALL_LOCATION_OPTIONS)
    catalogs["Dirección de la caída"] = [
        "Por delante · lado izquierdo de la imagen",
        "Por delante · lado derecho de la imagen",
        "Por delante · ambos lados",
        "Por la espalda",
    ]
    volume = load_catalog(catalog_dir / "volumen_y_acabados.json")
    labels = [item["label"] for item in volume["items"]]
    catalogs["Volumen"] = [v for v in labels if v in {"Bajo", "Medio", "Alto", "Muy alto"}]
    catalogs["Acabado"] = [v for v in labels if v not in {"Bajo", "Medio", "Alto", "Muy alto"}]
    catalogs["Peinado"] = [v for v in catalogs["Peinado"] if v not in {
        "Coleta alta", "Coleta baja", "Coleta lateral", "Coletas dobles",
        "Moño alto", "Moño bajo", "Moño lateral", "Moños dobles", "Trenzado",
    }]
    catalogs["Peinado"].extend(["Coleta", "Trenza", "Moño"])
    return catalogs


def build_adapted_prompt(catalogs: dict[str, list[str]]) -> str:
    sections = [
        "Analiza exclusivamente las características del cabello de la fotografía adjunta.",
        "Si también se adjunta la fotografía original completa, úsala solo como contexto; "
        "la referencia principal para describir el cabello es el recorte de pelo.",
        "ATENCIÓN ESPECIAL A LA DIRECCIÓN DE LA CAÍDA: observa con cuidado si el cabello cae realmente por delante del rostro, y desde qué lado de la imagen (izquierdo, derecho o ambos). No confundas que el pelo esté junto a la cara con que caiga por delante. Si no hay cabello cayendo por delante, indícalo expresamente como «No cae por delante» cuando sea una ausencia visible; si la zona está oculta o no puede determinarse, escribe «No determinable». No inventes una dirección ni deduzcas que cae por delante solo por la posición del peinado.",
        "ATENCIÓN A LOS TELÉFONOS MÓVILES Y OBJETOS OSCUROS: no confundas un teléfono móvil, su pantalla, una funda o carcasa negra, ni ningún otro objeto situado junto a la cara con cabello. Una carcasa negra no es evidencia de pelo negro. Identifica primero qué zonas pertenecen realmente al cabello y analiza únicamente esas zonas para color, longitud, textura, forma y demás características. Usa la fotografía original completa como contexto para reconocer objetos y separar el teléfono de la cabeza; si un objeto tapa el cabello, no rellenes la parte oculta por suposición y marca esa característica como «No determinable» cuando corresponda.",
        "Revisa todas las categorías siguientes, una por una. No inventes características "
        "ni valores que no estén en el catálogo. REGLA OBLIGATORIA: si no puedes identificar una característica con seguridad mirando la imagen, no adivines ni elijas la opción que parezca más probable. Indica claramente que no lo sabes y formula una pregunta concreta al usuario para que, mirando la fotografía, te lo aclare. No des por cerrada esa característica hasta recibir su respuesta. Distingue entre ausencia visible (por ejemplo, no cae pelo por delante) y falta de información (no se puede ver o decidir).",
        "PROCESO OBLIGATORIO DE ACLARACIÓN Y CORRECCIÓN: cuando preguntes al usuario por una o varias características, espera su respuesta. Después vuelve a redactar la clasificación completa, incorporando exactamente las correcciones que te haya indicado y manteniendo sin cambios los demás datos que ya habías identificado con seguridad. No entregues como respuesta final la clasificación provisional ni dejes la característica dudosa como «No determinable» si el usuario ya la ha aclarado. Si la respuesta del usuario corrige una observación anterior, prevalece la indicación del usuario. Al terminar, devuelve de nuevo todas las líneas definitivas en el formato «Categoría: valor», listas para copiar e importar en MotorLocal, sin preguntas pendientes ni explicaciones intercaladas. Si quedan otras dudas, pregunta primero por ellas y espera antes de emitir la clasificación definitiva.",
        "Cuando detectes flequillo, indica primero si hay flequillo y después su tipo. "
        "Haz lo mismo con capas/degradado y accesorios. "
        "En «Peinado» indica la categoría principal: «Suelto», «Coleta», «Trenza», «Moño» "
        "u otro estilo general del catálogo. Si eliges «Coleta», «Trenza» o «Moño», "
        "rellena también únicamente su categoría de detalle correspondiente con el tipo "
        "(por ejemplo, Coleta: Alta o Trenza: Doble). No repitas «Coleta alta», «Moño bajo» "
        "o «Trenzado» como valores de Peinado. Si el pelo es «Suelto», no rellenes los "
        "detalles de coleta, trenza ni moño. Conserva combinaciones reales cuando proceda "
        "(por ejemplo, un recogido con trenzas). Distingue ausencia de falta de visibilidad.",
        "Si el color es Fantasía, añade «Tono fantasía: valor» y elige el tono más concreto posible. "
        "Si el tono es «Combinación de varios tonos», añade «Color predominante: valor» con el tono que más superficie ocupa. "
        "Si el color es Mechas, añade «Tonos de las mechas: valores» y «Color predominante: valor» cuando se distingan. "
        "No confundas el color base con los tonos de las mechas. Si un dato no se distingue, escribe «No determinable».",
        "Analiza hacia dónde cae realmente el cabello; no describas aquí la raya ni la partición, que son un dato independiente. "
        "Añade una única categoría «Dirección de la caída» para cualquier peinado cuando la dirección sea visible: pelo suelto, coleta, trenza, moño o recogido. "
        "Por ejemplo, dos trenzas boxeadoras pueden caer hacia ambos lados; una coleta puede caer hacia delante, hacia la espalda o a un lado. "
        "En «Dirección de la caída» puedes combinar varias opciones en una misma respuesta, separadas por punto y coma: "
        "«Por delante · lado izquierdo de la imagen», «Por delante · lado derecho de la imagen», "
        "«Por delante · ambos lados» y «Por la espalda». "
        "Así, si una parte cae por delante a la izquierda y otra por la espalda, indica ambas opciones. "
        "No conviertas una caída mixta en una sola dirección. Si no se distingue, escribe «No determinable». "
        "No generes campos separados de disposición y lado: la dirección se registra una sola vez. "
        "La izquierda y derecha se refieren SIEMPRE a lo que aparece a izquierda/derecha para quien mira la fotografía, no a la anatomía de la persona. "
        "En «Ubicación exacta de la caída» describe dónde termina o reposa el cabello: por ejemplo, junto a la mejilla izquierda de la imagen, sobre el hombro derecho de la imagen, sobre ambos hombros, a la altura del pecho y/o por la espalda. Sé concreto y no deduzcas zonas ocultas. Si no se distingue, escribe «No determinable». "
        "No confundas la raya/partición con el lado hacia el que cae el cabello. La raya se registra por separado en «Partición» "
        "y puede aparecer con casi cualquier peinado, también con coletas, moños o dos trenzas; "
        "indícala siempre que sea visible, sin deducirla cuando no se vea. "
        "Devuelve una línea por característica con este formato exacto: "
        "«Categoría: valor». Usa los nombres de categoría y valores del catálogo. "
        "No añadas explicaciones entre las líneas.",
        "",
        "CATÁLOGO COMPLETO DE MOTORLOCAL:",
    ]
    for field, values in catalogs.items():
        sections.append(f"- {field}: " + " | ".join(values))
    sections.extend([
        "",
        "Incluye expresamente una línea para cada categoría que puedas evaluar. "
        "Para una característica no visible, usa «No determinable»; no la confundas con «No» "
        "o «Sin ...».",
    ])
    return "\n".join(sections)


def prepare_adapted_package(root: Path, original_path: Path, crop_path: Path,
                            catalog_dir: Path) -> Path:
    """Crea un paquete con la imagen original, el recorte y el prompt sincronizado."""
    root = Path(root)
    original_path = Path(original_path)
    crop_path = Path(crop_path)
    catalogs = load_learning_catalogs(catalog_dir)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    folder = root / "AprendizajeAdaptado" / stamp
    folder.mkdir(parents=True, exist_ok=False)
    shutil.copy2(original_path, folder / ("foto_original" + original_path.suffix.lower()))
    shutil.copy2(crop_path, folder / ("recorte_pelo" + crop_path.suffix.lower()))
    (folder / "mensaje.txt").write_text(
        build_adapted_prompt(catalogs), encoding="utf-8"
    )
    return folder


def parse_adapted_response(text: str, catalogs: dict[str, list[str]]) -> dict[str, str]:
    """Asocia una pareja categoría/valor solo cuando aparece en la misma línea."""
    result: dict[str, str] = {}
    if not text:
        return result

    VALUE_SYNONYMS = {
        "ondulada": "Ondulado", "onduladas": "Ondulado", "ondas": "Ondulado",
        "rizada": "Rizado", "rizadas": "Rizado",
        "lisa": "Liso", "lisas": "Liso",
    }

    def find_value(line: str, values: list[str]) -> str | None:
        folded = _fold(line)
        matches = []
        for value in values:
            candidate = _fold(value)
            if candidate and re.search(r"(?<!\\w)" + re.escape(candidate) + r"(?!\\w)", folded):
                matches.append(value)
        if matches:
            return max(matches, key=len)
        # Adjetivos naturales femeninos: «textura ondulada» -> «Ondulado».
        for word, canonical in VALUE_SYNONYMS.items():
            if canonical in values and re.search(r"(?<!\\w)" + re.escape(_fold(word)) + r"(?!\\w)", folded):
                return canonical
        return None

    for raw_line in text.splitlines():
        line = raw_line.strip().lstrip("-•* ").strip()
        folded = _fold(line)
        if not line:
            continue

        # Campos descriptivos de caída: se admite texto libre para conservar la ubicación concreta.
        location_free_text_handled = False
        direction_free_text_handled = False
        if ":" in line:
            raw_field, raw_value = line.split(":", 1)
            field_key = _fold(raw_field.strip())
            custom_fields = {
                "direccion de la caida": "Dirección de la caída",
                "disposicion del cabello": "Dirección de la caída",
                "caida del cabello": "Dirección de la caída",
                "lado de caida (imagen)": "Dirección de la caída",
                "lado de caida": "Dirección de la caída",
                "ubicacion exacta de la caida": "Ubicación exacta de la caída",
                "donde cae el cabello": "Ubicación exacta de la caída",
            }
            custom_field = custom_fields.get(field_key)
            location_free_text_handled = custom_field == "Ubicación exacta de la caída"
            direction_free_text_handled = custom_field == "Dirección de la caída"
            custom_value = raw_value.strip().strip("«»\"")
            if custom_field and custom_value and _fold(custom_value) not in {
                "no determinable", "no identificado", "no especificado", "no visible"
            }:
                if custom_field == "Dirección de la caída":
                    # La disposición antigua suele aportar más detalle que el
                    # simple lado. No permitir que una línea posterior lo degrade.
                    has_specific_direction = any(
                        token in _fold(custom_value)
                        for token in ("izquierda", "derecha", "ambos", "atrás", "atras", "delante", "adelante")
                    )
                    priority = 3 if field_key == "direccion de la caida" else (
                        2 if field_key in {"disposicion del cabello", "caida del cabello"}
                        and has_specific_direction else 1
                    )
                    previous_priority = result.get("_prioridad_direccion_caida", 0)
                    if priority >= previous_priority:
                        result[custom_field] = custom_value
                        result["_prioridad_direccion_caida"] = priority
                else:
                    result[custom_field] = custom_value

        # El tono fantasía solo es válido cuando el color principal es Fantasía.
        if "fantasia" in folded and ("color" in folded or "tono" in folded):
            if "color" in folded:
                result["Color"] = "Fantasía"
            fantasy_tone = find_value(line, catalogs.get("Tono fantasía", []))
            if fantasy_tone:
                result["Tono fantasía"] = fantasy_tone

        # Los selectores padre se deducen de expresiones explícitas.
        if "flequillo" in folded:
            if re.search(r"\b(sin|no tiene|no lleva|ausencia de)\b", folded):
                result["Flequillo"] = "Sin flequillo"
            else:
                value = find_value(line, catalogs.get("Tipo de flequillo", []))
                if value and _fold(value) != "sin flequillo":
                    result["Flequillo"] = "Con flequillo"
                    result["Tipo de flequillo"] = value
        if "capas" in folded or "degradado" in folded:
            if re.search(r"\b(sin|no tiene|no lleva|ausencia de)\b", folded):
                result["Capas y degradados"] = "Sin capas ni degradado"
            else:
                value = find_value(line, catalogs.get("Tipo de capas y degradados", []))
                if value and _fold(value) != "sin capas":
                    result["Capas y degradados"] = "Con capas o degradado"
                    result["Tipo de capas y degradados"] = value
        if "accesorio" in folded:
            if re.search(r"\b(sin|no tiene|no lleva|ausencia de)\b", folded):
                result["Accesorios"] = "Sin accesorios"
            else:
                value = find_value(line, catalogs.get("Tipo de accesorio", []))
                if value:
                    result["Accesorios"] = "Con accesorios"
                    result["Tipo de accesorio"] = value

        for field, aliases in FIELD_ALIASES.items():
            if field == "Ubicación exacta de la caída" and location_free_text_handled:
                continue
            if field == "Dirección de la caída" and direction_free_text_handled:
                continue
            if field not in catalogs or not any(_fold(alias) in folded for alias in aliases):
                continue
            if field == "Tonos de las mechas":
                raw_value = line.split(":", 1)[1].strip() if ":" in line else ""
                matched = []
                folded_raw = _fold(raw_value)
                for candidate in sorted(catalogs[field], key=len, reverse=True):
                    folded_candidate = _fold(candidate)
                    if folded_candidate in folded_raw and not any(
                        folded_candidate in _fold(existing) for existing in matched
                    ):
                        matched.append(candidate)
                value = "; ".join(matched)
            else:
                value = find_value(line, catalogs[field])
            if value and _fold(value) not in {"no determinable", "no identificado", "no especificado"}:
                result[field] = value

        # Expresiones naturales cortas acordadas: «Flequillo recto»,
        # «Textura ondulada», «Coleta alta». No se aceptan palabras aisladas.
        if "coleta" in folded:
            value = find_value(line, catalogs.get("Coleta", []))
            if value:
                result.setdefault("Peinado", "Coleta")
                result["Coleta"] = value
        if "trenza" in folded:
            value = find_value(line, catalogs.get("Trenza", []))
            if value:
                result.setdefault("Peinado", "Trenza")
                result["Trenza"] = value
        if "moño" in folded or "mono" in folded:
            value = find_value(line, catalogs.get("Moño", []))
            if value:
                result.setdefault("Peinado", "Moño")
                result["Moño"] = value

    result.pop("_prioridad_direccion_caida", None)
    return normalize_attributes(result)
