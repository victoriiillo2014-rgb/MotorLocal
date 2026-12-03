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
    assert result["Peinado"] == "Coleta"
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
    assert result["Dirección de la caída"] == "Por delante · lado derecho de la imagen"
    assert "Disposición del cabello" not in result
    assert "Lado de caída (imagen)" not in result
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
    assert "Dirección de la caída" in prompt
    assert "Lado de caída (imagen)" not in prompt
    assert "izquierda de la imagen" in prompt
    assert "no a la anatomía de la persona" in prompt
    assert "Ubicación exacta de la caída" in prompt
    assert "Por delante · lado izquierdo de la imagen" in prompt
    assert "Por la espalda" in prompt
    assert "separadas por punto y coma" in prompt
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
            "Dirección de la caída": [
                "Hacia la izquierda de la imagen",
                "Hacia la derecha de la imagen",
                "Hacia ambos lados",
                "Hacia la espalda",
                "Hacia delante (tapando parte del rostro)",
            ],
        },
    )
    assert result["Dirección de la caída"] == "Por delante · lado izquierdo de la imagen"
    assert "Disposición del cabello" not in result
    assert "Lado de caída (imagen)" not in result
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


def test_direction_parser_handles_boxer_braids_and_legacy_side_alias():
    result = parse_adapted_response(
        "Peinado: Trenza\n"
        "Trenza: Doble\n"
        "Disposición del cabello: Suelto hacia ambos lados\n"
        "Lado de caída (imagen): Ambos lados\n"
        "Ubicación exacta de la caída: Las dos trenzas caen por delante sobre ambos hombros",
        {**CATALOGS, "Trenza": ["Doble"], "Dirección de la caída": [
            "Hacia la izquierda de la imagen", "Hacia la derecha de la imagen",
            "Hacia ambos lados", "Hacia la espalda",
            "Hacia delante (tapando parte del rostro)",
        ]},
    )
    assert result["Peinado"] == "Trenza"
    assert result["Trenza"] == "Doble"
    assert result["Dirección de la caída"] == "Por delante · ambos lados"
    assert "Disposición del cabello" not in result
    assert "Lado de caída (imagen)" not in result
    assert result["Ubicación exacta de la caída"] == (
        "Las dos trenzas caen por delante sobre ambos hombros"
    )



def test_parses_fantasy_combination_with_predominant_color():
    from motorlocal.core.adapted_learning import parse_adapted_response

    catalogs = {
        **CATALOGS,
        "Tono fantasía": ["Rosa pastel", "Combinación de varios tonos"],
        "Color predominante": ["Azul eléctrico", "Rosa pastel", "Violeta"],
    }
    result = parse_adapted_response(
        "Color: Fantasía\n"
        "Tono fantasía: Combinación de varios tonos\n"
        "Color predominante: Azul eléctrico",
        catalogs,
    )
    assert result["Color"] == "Fantasía"
    assert result["Tono fantasía"] == "Combinación de varios tonos"
    assert result["Color predominante"] == "Azul eléctrico"


def test_parses_highlight_tones_and_predominant_color():
    from motorlocal.core.adapted_learning import parse_adapted_response

    catalogs = {
        **{**CATALOGS, "Color": [*CATALOGS["Color"], "Mechas"]},
        "Tonos de las mechas": ["Rubio miel", "Cobrizo", "Caramelo"],
        "Color predominante": ["Rubio miel", "Cobrizo", "Caramelo"],
    }
    result = parse_adapted_response(
        "Color: Mechas\n"
        "Tonos de las mechas: Rubio miel y cobrizo\n"
        "Color predominante: Rubio miel",
        catalogs,
    )
    assert result["Color"] == "Mechas"
    assert result["Tonos de las mechas"] == "Rubio miel; Cobrizo"
    assert result["Color predominante"] == "Rubio miel"


def test_parses_mixed_hair_fall_locations_in_one_field():
    value = "Cae por la izquierda delante sobre el hombro y también por detrás por la espalda"
    result = parse_adapted_response(
        "Ubicación exacta de la caída: " + value,
        {**CATALOGS, "Ubicación exacta de la caída": [
            "Sobre el hombro izquierdo de la imagen", "Por la espalda"
        ]},
    )
    assert result["Ubicación exacta de la caída"] == value



def test_parses_multiple_hair_fall_directions_without_collapsing_them():
    from motorlocal.core.adapted_learning import parse_adapted_response

    catalogs = {
        **CATALOGS,
        "Dirección de la caída": [
            "Por delante · lado izquierdo de la imagen",
            "Por delante · lado derecho de la imagen",
            "Por delante · ambos lados",
            "Por la espalda",
        ],
    }
    result = parse_adapted_response(
        "Peinado: Suelto\n"
        "Dirección de la caída: Por delante · lado izquierdo de la imagen; Por la espalda",
        catalogs,
    )
    assert result["Dirección de la caída"] == (
        "Por delante · lado izquierdo de la imagen; Por la espalda"
    )
