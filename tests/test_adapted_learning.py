from motorlocal.core.adapted_learning import parse_adapted_response


CATALOGS = {
    "Color": ["Negro", "Castaño", "Fantasía"],
    "Tono fantasía": ["Rosa pastel", "Azul eléctrico", "Verde neón"],
    "Textura": ["Liso", "Ligeramente ondulado", "Ondulado", "Rizado"],
    "Tipo de flequillo": ["Sin flequillo", "Recto", "Desfilado", "De cortina"],
    "Flequillo": ["Sin flequillo", "Con flequillo"],
    "Coleta": ["Alta", "Baja", "Media", "Lateral"],
    "Peinado": ["Suelto", "Recogido"],
}


def test_maps_two_word_pair_to_its_category():
    result = parse_adapted_response(
        "Flequillo recto\nTextura ondulada\nColeta alta", CATALOGS
    )
    assert result["Flequillo"] == "Con flequillo"
    assert result["Tipo de flequillo"] == "Recto"
    assert result["Textura"] == "Ondulado"
    assert result["Peinado"] == "Recogido"
    assert result["Coleta"] == "Alta"


def test_explicit_absence_removes_dependent_detail():
    result = parse_adapted_response("No tiene flequillo", CATALOGS)
    assert result["Flequillo"] == "Sin flequillo"
    assert "Tipo de flequillo" not in result


def test_unrelated_words_do_not_mark_a_field():
    result = parse_adapted_response("La fotografía tiene un fondo recto", CATALOGS)
    assert result == {}


def test_maps_fantasy_color_and_specific_tone():
    result = parse_adapted_response(
        "Color: Fantasía\nTono fantasía: Azul eléctrico", CATALOGS
    )
    assert result["Color"] == "Fantasía"
    assert result["Tono fantasía"] == "Azul eléctrico"


def test_tone_fantasy_alone_implies_fantasy_color():
    result = parse_adapted_response("Tono fantasía: Rosa pastel", CATALOGS)
    assert result["Color"] == "Fantasía"
    assert result["Tono fantasía"] == "Rosa pastel"



def test_parses_hair_fall_direction_and_exact_location_as_free_text():
    result = parse_adapted_response(
        "Disposición del cabello: Suelto y cayendo hacia un lado\n"
        "Lado de caída (imagen): Derecha de la imagen\n"
        "Ubicación exacta de la caída: Sobre el hombro derecho de la imagen",
        CATALOGS,
    )
    assert result["Disposición del cabello"] == "Suelto y cayendo hacia un lado"
    assert result["Lado de caída (imagen)"] == "Derecha de la imagen"
    assert result["Ubicación exacta de la caída"] == "Sobre el hombro derecho de la imagen"


def test_custom_hair_fall_fields_ignore_non_determinable_values():
    result = parse_adapted_response(
        "Disposición del cabello: No determinable\n"
        "Lado de caída (imagen): No determinable\n"
        "Ubicación exacta de la caída: No determinable",
        CATALOGS,
    )
    assert result == {}


def test_google_prompt_explains_image_relative_left_and_right():
    from motorlocal.core.adapted_learning import build_adapted_prompt

    prompt = build_adapted_prompt(CATALOGS)
    assert "Lado de caída (imagen)" in prompt
    assert "Izquierda de la imagen" in prompt
    assert "no a la anatomía de la persona" in prompt
    assert "Ubicación exacta de la caída" in prompt
    assert "Partición" in prompt


def test_imports_google_hair_fall_fields_with_full_location_text():
    result = parse_adapted_response(
        "Color: Castaño medio\n"
        "Longitud: Largo\n"
        "Textura: Liso\n"
        "Disposición del cabello: Suelto hacia la izquierda de la imagen\n"
        "Lado de caída (imagen): Izquierda de la imagen\n"
        "Ubicación exacta de la caída: La sección principal cae hacia delante "
        "sobre el hombro izquierdo de la imagen llegando por debajo del pecho, "
        "mientras que el resto cae hacia atrás por la espalda hasta media espalda",
        {
            **CATALOGS,
            "Color": ["Castaño medio"],
            "Longitud": ["Largo"],
            "Disposición del cabello": [
                "Suelto hacia la izquierda de la imagen",
                "Suelto hacia la derecha de la imagen",
                "Suelto hacia ambos lados",
                "Suelto hacia atrás (por detrás)",
                "Caída hacia delante (tapando parte del rostro)",
            ],
            "Lado de caída (imagen)": [
                "Izquierda de la imagen", "Derecha de la imagen", "Ambos lados"
            ],
        },
    )
    assert result["Disposición del cabello"] == "Suelto hacia la izquierda de la imagen"
    assert result["Lado de caída (imagen)"] == "Izquierda de la imagen"
    assert result["Ubicación exacta de la caída"] == (
        "La sección principal cae hacia delante sobre el hombro izquierdo de la imagen "
        "llegando por debajo del pecho, mientras que el resto cae hacia atrás por la "
        "espalda hasta media espalda"
    )


def test_google_prompt_keeps_parting_independent_of_hairstyle():
    from motorlocal.core.adapted_learning import build_adapted_prompt

    prompt = build_adapted_prompt(CATALOGS)
    assert "puede aparecer con casi cualquier peinado" in prompt
    assert "también con coletas, moños o dos trenzas" in prompt
    assert "Si el pelo es «Suelto», no rellenes los detalles" in prompt
