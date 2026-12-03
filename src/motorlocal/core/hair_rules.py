"""Reglas comunes de coherencia para clasificar y aprender características del cabello."""

from __future__ import annotations

FIELDS = [
    "Color", "Tono fantasía", "Longitud", "Textura", "Flequillo", "Tipo de flequillo",
    "Peinado", "Corte", "Recogido", "Coleta", "Trenza", "Moño",
    "Capas y degradados", "Tipo de capas y degradados", "Partición",
    "Peluca o extensión", "Accesorios", "Tipo de accesorio", "Volumen", "Acabado",
    "Disposición del cabello", "Lado de caída (imagen)", "Ubicación exacta de la caída",
]

PARENT_OPTIONS = {
    "Flequillo": ["Sin flequillo", "Con flequillo"],
    "Capas y degradados": ["Sin capas ni degradado", "Con capas o degradado"],
    "Accesorios": ["Sin accesorios", "Con accesorios"],
}

DETAIL_FIELDS = {
    "Tipo de flequillo": "Flequillo",
    "Tipo de capas y degradados": "Capas y degradados",
    "Tipo de accesorio": "Accesorios",
}

NO_VALUES = {
    "Flequillo": {"sin flequillo", "falta flequillo", "no tiene flequillo", "no lleva flequillo", "no", "ninguno", "ninguna"},
    "Capas y degradados": {"sin capas", "sin capas ni degradado", "sin degradado", "falta capas", "no tiene capas", "no lleva capas", "no"},
    "Accesorios": {"sin accesorios", "sin accesorio", "falta accesorio", "falta accesorios", "no tiene accesorio", "no tiene accesorios", "no lleva accesorio", "no lleva accesorios", "ningún accesorio", "ningun accesorio", "ninguno", "ninguna", "no"},
}

def _text(value):
    return str(value or "").strip()

def _has(value, *tokens):
    value = _text(value).casefold()
    return any(token in value for token in tokens)

def is_field_applicable(field, attributes):
    """Indica si una categoría dependiente tiene sentido con los datos actuales."""
    attrs = attributes or {}
    if field in DETAIL_FIELDS:
        parent = DETAIL_FIELDS[field]
        return _has(attrs.get(parent), "con flequillo") if parent == "Flequillo" else (
            _has(attrs.get(parent), "con capas", "con degradado") if parent == "Capas y degradados"
            else _has(attrs.get(parent), "con accesorios")
        )
    if field == "Coleta":
        return _has(attrs.get("Peinado"), "coleta") or bool(attrs.get("Coleta"))
    if field == "Trenza":
        return _has(attrs.get("Peinado"), "trenz") or bool(attrs.get("Trenza"))
    if field == "Moño":
        return _has(attrs.get("Peinado"), "moño", "mono") or bool(attrs.get("Moño"))
    if field == "Recogido":
        return _has(attrs.get("Peinado"), "recog", "semirrecog", "coleta", "moño", "trenz")
    return True

def normalize_attributes(attributes):
    """Normaliza fichas antiguas y elimina detalles que contradicen sus selectores."""
    result = {_text(k): _text(v) for k, v in (attributes or {}).items() if _text(v)}
    if "Tono fantasía" in result:
        if not result.get("Color"):
            result["Color"] = "Fantasía"
        elif not _has(result.get("Color"), "fantasía", "fantasia"):
            result.pop("Tono fantasía", None)

    # Compatibilidad con fichas antiguas: antes el selector padre y el tipo
    # estaban mezclados en un único campo.
    for parent, detail, no_values, yes_label, no_label in (
        ("Flequillo", "Tipo de flequillo", NO_VALUES["Flequillo"], "Con flequillo", "Sin flequillo"),
        ("Capas y degradados", "Tipo de capas y degradados", NO_VALUES["Capas y degradados"], "Con capas o degradado", "Sin capas ni degradado"),
        ("Accesorios", "Tipo de accesorio", NO_VALUES["Accesorios"], "Con accesorios", "Sin accesorios"),
    ):
        value = result.get(parent, "")
        detail_value = result.get(detail, "")
        # Algunas respuestas del examen expresan la ausencia en el campo de
        # detalle (por ejemplo, "Tipo de accesorio: Falta accesorio").
        # Debe convertirse en ausencia, nunca en un accesorio positivo.
        if detail_value and detail_value.casefold() in no_values:
            result[parent] = no_label
            result.pop(detail, None)
            value = no_label
        if value and value.casefold() not in {yes_label.casefold(), no_label.casefold()}:
            if value.casefold() in no_values:
                result[parent] = no_label
                result.pop(detail, None)
            else:
                result[parent] = yes_label
                result.setdefault(detail, value)
        if result.get(parent, "").casefold() == no_label.casefold():
            result.pop(detail, None)
        elif result.get(detail):
            result[parent] = yes_label

    # Los tipos de peinado se guardan en sus categorías propias, no duplicados
    # como "Coleta alta", "Moño bajo" o "Trenzado" dentro de Peinado.
    hairstyle = result.get("Peinado", "")
    if _has(hairstyle, "coleta alta", "coleta baja", "coleta lateral", "coletas dobles"):
        result.setdefault("Coleta", hairstyle)
        result["Peinado"] = "Recogido"
    elif _has(hairstyle, "moño alto", "moño bajo", "moño lateral", "moños dobles"):
        result.setdefault("Moño", hairstyle)
        result["Peinado"] = "Recogido"
    elif _has(hairstyle, "trenzado"):
        result.setdefault("Trenza", "Trenza")
        result["Peinado"] = "Recogido"

    for field in ("Coleta", "Trenza", "Moño", "Recogido"):
        if field in result and not is_field_applicable(field, result):
            result.pop(field, None)
    return result

def visible_fields(attributes):
    """Lista de campos visibles para el formulario con la selección actual."""
    return [field for field in FIELDS if is_field_applicable(field, attributes)]

def filtered_options(field, options, attributes):
    """Evita ofrecer valores incompatibles y no altera los catálogos originales."""
    values = list(options)
    if field == "Tipo de flequillo":
        values = [value for value in values if value.casefold() != "sin flequillo"]
    elif field == "Tipo de capas y degradados":
        values = [value for value in values if value.casefold() != "sin capas"]
    if field == "Peinado":
        excluded = ("coleta alta", "coleta baja", "coleta lateral", "coletas dobles",
                    "moño alto", "moño bajo", "moño lateral", "moños dobles", "trenzado")
        values = [value for value in values if not any(token in value.casefold() for token in excluded)]
    return values
