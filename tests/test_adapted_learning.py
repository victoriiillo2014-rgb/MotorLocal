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
