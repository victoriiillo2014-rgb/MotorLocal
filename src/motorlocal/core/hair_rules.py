"""Reglas comunes de coherencia para clasificar y aprender características del cabello."""

from __future__ import annotations

FALL_LOCATION_OPTIONS = [
    "Junto a la mejilla izquierda de la imagen",
    "Junto a la mejilla derecha de la imagen",
    "Sobre el hombro izquierdo de la imagen",
    "Sobre el hombro derecho de la imagen",
    "Sobre ambos hombros",
    "Sobre el pecho",
    "Por la espalda",
    "Por detrás de la cabeza (nuca)",
    "Sobre la frente",
    "A ambos lados del rostro"
]

FIELDS = [
    "Color", "Tono fantasía", "Tonos de las mechas", "Color predominante", "Longitud", "Textura", "Flequillo", "Tipo de flequillo",
    "Peinado", "Corte", "Recogido", "Coleta", "Trenza", "Moño",
    "Capas y degradados", "Tipo de capas y degradados", "Partición",
    "Peluca o extensión", "Accesorios", "Tipo de accesorio", "Volumen", "Acabado",
    "Dirección de la caída", "Ubicación exacta de la caída",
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
    if field == "Tono fantasía":
        return _has(attrs.get("Color"), "fantasía", "fantasia")
    if field == "Tonos de las mechas":
        return _has(attrs.get("Color"), "mechas")
    if field == "Color predominante":
        color = _text(attrs.get("Color")).casefold()
        fantasy_tone = _text(attrs.get("Tono fantasía")).casefold()
        return (
            ("fantasía" in color or "fantasia" in color)
            and "combinación de varios tonos" in fantasy_tone
        ) or (
            "mechas" in color
            and bool(_text(attrs.get("Tonos de las mechas")))
        )
    if field in {"Dirección de la caída", "Ubicación exacta de la caída"}:
        # Cualquier peinado puede tener una dirección de caída visible:
        # dos trenzas pueden caer a ambos lados, una coleta hacia delante, etc.
        # Solo mostramos estos campos cuando ya se ha elegido un peinado.
        return bool(_text(attrs.get("Peinado")))
    if field in DETAIL_FIELDS:
        parent = DETAIL_FIELDS[field]
        return _has(attrs.get(parent), "con flequillo") if parent == "Flequillo" else (
            _has(attrs.get(parent), "con capas", "con degradado") if parent == "Capas y degradados"
            else _has(attrs.get(parent), "con accesorios")
        )
    if field in {"Coleta", "Trenza", "Moño"}:
        # Cada tipo detallado depende de la categoría principal Peinado.
        # Si el usuario ha elegido expresamente «Suelto» (u otro estilo
        # incompatible), no mostramos selectores de recogidos por accidente.
        hairstyle = _text(attrs.get("Peinado"))
        token_by_field = {
            "Coleta": ("coleta",),
            "Trenza": ("trenz",),
            "Moño": ("moño", "mono"),
        }
        if _has(hairstyle, *token_by_field[field]):
            return True
        if _has(hairstyle, "recog", "semirrecog"):
            # Un recogido general puede incorporar trenzas, coletas o moños;
            # mostramos esos detalles solo si el análisis ha detectado alguno.
            return bool(attrs.get(field))
        if not hairstyle:
            # Compatibilidad con fichas antiguas que solo guardaban el detalle.
            return bool(attrs.get(field))
        return False
    if field == "Recogido":
        return _has(attrs.get("Peinado"), "recog", "semirrecog")
    return True

def normalize_attributes(attributes):
    """Normaliza fichas antiguas y elimina detalles que contradicen sus selectores."""
    result = {_text(k): _text(v) for k, v in (attributes or {}).items() if _text(v)}
    if "Tono fantasía" in result:
        if not result.get("Color"):
            result["Color"] = "Fantasía"
        elif not _has(result.get("Color"), "fantasía", "fantasia"):
            result.pop("Tono fantasía", None)

    # No conservar selectores dependientes cuando se cambia el color principal
    # o se deja de indicar una combinación de varios tonos.
    if not is_field_applicable("Tonos de las mechas", result):
        result.pop("Tonos de las mechas", None)
    if not is_field_applicable("Color predominante", result):
        result.pop("Color predominante", None)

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

    # Migra fichas antiguas que mezclaban la categoría y el subtipo
    # (por ejemplo, «Coleta alta» dentro de Peinado) al nuevo esquema padre/hijo.
    hairstyle = result.get("Peinado", "")
    folded_hairstyle = hairstyle.casefold()
    legacy_migrations = {
        "coleta alta": ("Coleta", "Alta"),
        "coleta baja": ("Coleta", "Baja"),
        "coleta lateral": ("Coleta", "Lateral"),
        "coletas dobles": ("Coleta", "Doble"),
        "moño alto": ("Moño", "Alto"),
        "moño bajo": ("Moño", "Bajo"),
        "moño lateral": ("Moño", "Lateral"),
        "moños dobles": ("Moño", "Doble"),
        "mono alto": ("Moño", "Alto"),
        "mono bajo": ("Moño", "Bajo"),
        "trenzado": ("Trenza", "Trenza"),
    }
    for phrase, (field, detail) in legacy_migrations.items():
        if phrase in folded_hairstyle:
            result.setdefault(field, detail)
            result["Peinado"] = field
            break

    # Si solo existe una ficha hija antigua, reconstruye su categoría principal.
    if not result.get("Peinado"):
        for field in ("Coleta", "Trenza", "Moño"):
            if result.get(field):
                result["Peinado"] = field
                break

    # Si hay una categoría principal explícita, descarta solo los detalles
    # incompatibles; si falta el padre, conserva los datos heredados.
    for field in ("Coleta", "Trenza", "Moño", "Recogido"):
        if field in result and not is_field_applicable(field, result):
            result.pop(field, None)

    # Unifica los dos campos antiguos de dirección en uno solo. Si ambos
    # existen, prioriza la antigua disposición (más descriptiva) sobre el lado.
    direction = result.get("Dirección de la caída", "")
    if not direction:
        disposition = result.pop("Disposición del cabello", "")
        side = result.pop("Lado de caída (imagen)", "")
        # Si la disposición antigua solo decía «hacia un lado», conserva
        # el lado concreto que venía en el segundo campo.
        folded_disposition = disposition.casefold()
        has_specific_direction = any(
            token in folded_disposition
            for token in ("izquierda", "derecha", "ambos", "atrás", "atras", "delante", "adelante")
        )
        legacy = disposition if has_specific_direction or not side else side
        if legacy:
            folded = legacy.casefold()
            replacements = (
                ("suelto hacia la izquierda de la imagen", "Hacia la izquierda de la imagen"),
                ("suelto hacia la derecha de la imagen", "Hacia la derecha de la imagen"),
                ("suelto hacia ambos lados", "Hacia ambos lados"),
                ("suelto hacia atrás (por detrás)", "Hacia la espalda"),
                ("hacia atrás (por detrás)", "Hacia la espalda"),
                ("hacia la espalda", "Hacia la espalda"),
                ("caída hacia delante (tapando parte del rostro)", "Hacia delante (tapando parte del rostro)"),
                ("izquierda de la imagen", "Hacia la izquierda de la imagen"),
                ("derecha de la imagen", "Hacia la derecha de la imagen"),
                ("ambos lados", "Hacia ambos lados"),
            )
            result["Dirección de la caída"] = next(
                (canonical for phrase, canonical in replacements if phrase in folded),
                legacy,
            )
    else:
        result.pop("Disposición del cabello", None)
        result.pop("Lado de caída (imagen)", None)
        folded = direction.casefold()
        replacements = (
            ("suelto hacia la izquierda de la imagen", "Hacia la izquierda de la imagen"),
            ("suelto hacia la derecha de la imagen", "Hacia la derecha de la imagen"),
            ("suelto hacia ambos lados", "Hacia ambos lados"),
            ("suelto hacia atrás (por detrás)", "Hacia la espalda"),
            ("hacia atrás (por detrás)", "Hacia la espalda"),
            ("hacia la espalda", "Hacia la espalda"),
            ("caída hacia delante (tapando parte del rostro)", "Hacia delante (tapando parte del rostro)"),
            ("izquierda de la imagen", "Hacia la izquierda de la imagen"),
            ("derecha de la imagen", "Hacia la derecha de la imagen"),
            ("ambos lados", "Hacia ambos lados"),
        )
        result["Dirección de la caída"] = next(
            (canonical for phrase, canonical in replacements if phrase in folded),
            direction,
        )

    # La partición/raya no depende del peinado: puede coexistir con suelto,
    # coleta, moño, trenzas o cualquier otro estilo.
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
