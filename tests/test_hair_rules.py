from motorlocal.core.hair_rules import (
    filtered_options, is_field_applicable, normalize_attributes,
)


def test_legacy_bangs_are_migrated_to_parent_and_detail():
    attrs = normalize_attributes({"Flequillo": "Recto"})
    assert attrs["Flequillo"] == "Con flequillo"
    assert attrs["Tipo de flequillo"] == "Recto"


def test_no_bangs_removes_incompatible_detail():
    attrs = normalize_attributes({
        "Flequillo": "Sin flequillo",
        "Tipo de flequillo": "Recto",
    })
    assert attrs == {"Flequillo": "Sin flequillo"}
    assert not is_field_applicable("Tipo de flequillo", attrs)


def test_detail_is_only_applicable_when_parent_is_enabled():
    assert not is_field_applicable("Tipo de accesorio", {"Accesorios": "Sin accesorios"})
    assert is_field_applicable("Tipo de accesorio", {"Accesorios": "Con accesorios"})


def test_hairstyle_specific_fields_follow_general_hairstyle():
    assert is_field_applicable("Coleta", {"Peinado": "Coleta"})
    assert not is_field_applicable("Coleta", {"Peinado": "Suelto"})
    attrs = normalize_attributes({"Peinado": "Coleta alta"})
    assert attrs["Coleta"] == "Alta"
    assert attrs["Peinado"] == "Coleta"


def test_incompatible_detail_options_are_filtered():
    assert "Sin flequillo" not in filtered_options(
        "Tipo de flequillo", ["Sin flequillo", "Recto"], {}
    )
    assert "Coleta alta" not in filtered_options(
        "Peinado", ["Suelto", "Coleta alta"], {}
    )


def test_missing_accessory_phrases_are_saved_as_absence_not_positive_detail():
    for field in ("Accesorios", "Tipo de accesorio"):
        attrs = normalize_attributes({field: "Falta accesorio"})
        assert attrs == {"Accesorios": "Sin accesorios"}
        assert not is_field_applicable("Tipo de accesorio", attrs)


def test_missing_bangs_and_layers_are_normalized_without_crashing():
    bangs = normalize_attributes({"Tipo de flequillo": "Falta flequillo"})
    layers = normalize_attributes({"Capas y degradados": "No lleva capas"})
    assert bangs == {"Flequillo": "Sin flequillo"}
    assert layers == {"Capas y degradados": "Sin capas ni degradado"}



def test_hair_fall_fields_are_part_of_the_shared_attribute_schema():
    from motorlocal.core.hair_rules import FIELDS

    assert "Dirección de la caída" in FIELDS
    assert "Disposición del cabello" not in FIELDS
    assert "Lado de caída (imagen)" not in FIELDS
    assert "Ubicación exacta de la caída" in FIELDS


def test_hair_fall_attributes_are_preserved_by_normalization():
    attrs = normalize_attributes({
        "Disposición del cabello": "Suelto y cayendo hacia un lado",
        "Lado de caída (imagen)": "Derecha de la imagen",
        "Ubicación exacta de la caída": "Sobre el hombro derecho de la imagen",
    })
    assert attrs["Dirección de la caída"] == "Por delante · lado derecho de la imagen"
    assert "Disposición del cabello" not in attrs
    assert "Lado de caída (imagen)" not in attrs
    assert attrs["Ubicación exacta de la caída"] == "Sobre el hombro derecho de la imagen"


def test_hairstyle_detail_fields_follow_selected_parent_without_duplicates():
    from motorlocal.core.hair_rules import is_field_applicable, normalize_attributes

    assert is_field_applicable("Coleta", {"Peinado": "Coleta"})
    assert is_field_applicable("Trenza", {"Peinado": "Trenza"})
    assert is_field_applicable("Moño", {"Peinado": "Moño"})
    assert not is_field_applicable("Moño", {"Peinado": "Suelto"})
    assert not is_field_applicable("Coleta", {"Peinado": "Suelto"})
    assert not is_field_applicable("Trenza", {"Peinado": "Suelto"})

    old_coleta = normalize_attributes({"Peinado": "Coleta alta"})
    assert old_coleta == {"Peinado": "Coleta", "Coleta": "Alta"}
    old_mono = normalize_attributes({"Peinado": "Moño bajo"})
    assert old_mono == {"Peinado": "Moño", "Moño": "Bajo"}


def test_parting_is_independent_and_can_coexist_with_two_braids():
    attrs = normalize_attributes({
        "Peinado": "Trenza",
        "Trenza": "Doble",
        "Partición": "Raya central",
    })
    assert attrs["Peinado"] == "Trenza"
    assert attrs["Trenza"] == "Doble"
    assert attrs["Partición"] == "Raya central"


def test_hair_fall_direction_is_available_for_any_hairstyle_but_parting_is_independent():
    from motorlocal.core.hair_rules import is_field_applicable

    assert is_field_applicable("Dirección de la caída", {"Peinado": "Suelto"})
    assert is_field_applicable("Dirección de la caída", {"Peinado": "Coleta"})
    assert is_field_applicable("Dirección de la caída", {"Peinado": "Trenza"})
    assert is_field_applicable("Dirección de la caída", {"Peinado": "Moño"})
    assert is_field_applicable("Ubicación exacta de la caída", {"Peinado": "Trenza"})
    assert not is_field_applicable("Dirección de la caída", {})
    assert is_field_applicable("Partición", {"Peinado": "Trenza"})
    assert is_field_applicable("Partición", {"Peinado": "Moño"})


def test_general_updo_can_retain_a_detected_braid_detail():
    from motorlocal.core.hair_rules import is_field_applicable, normalize_attributes

    attrs = normalize_attributes({
        "Peinado": "Recogido elaborado",
        "Trenza": "Doble",
        "Partición": "Raya central",
    })
    assert is_field_applicable("Trenza", attrs)
    assert attrs["Trenza"] == "Doble"
    assert attrs["Partición"] == "Raya central"


def test_fantasy_tone_field_only_appears_for_fantasy_color():
    assert is_field_applicable("Tono fantasía", {"Color": "Fantasía"})
    assert is_field_applicable("Tono fantasía", {"Color": "Fantasia"})
    assert not is_field_applicable("Tono fantasía", {"Color": "Castaño oscuro"})
    assert not is_field_applicable("Tono fantasía", {})



def test_fantasy_combination_shows_predominant_color_only_when_combined():
    assert is_field_applicable(
        "Color predominante",
        {"Color": "Fantasía", "Tono fantasía": "Combinación de varios tonos"},
    )
    assert not is_field_applicable(
        "Color predominante",
        {"Color": "Fantasía", "Tono fantasía": "Azul eléctrico"},
    )
    assert is_field_applicable(
        "Tono fantasía", {"Color": "Fantasía"}
    )


def test_highlight_color_fields_depend_on_mechas_and_tones():
    assert is_field_applicable("Tonos de las mechas", {"Color": "Mechas"})
    assert not is_field_applicable("Tonos de las mechas", {"Color": "Castaño"})
    assert not is_field_applicable("Color predominante", {"Color": "Mechas"})
    assert is_field_applicable(
        "Color predominante",
        {"Color": "Mechas", "Tonos de las mechas": "Rubio miel; Cobrizo"},
    )



def test_color_normalization_discards_inapplicable_mecha_and_predominant_details():
    attrs = normalize_attributes({
        "Color": "Castaño",
        "Tono fantasía": "Combinación de varios tonos",
        "Tonos de las mechas": "Rubio miel; Cobrizo",
        "Color predominante": "Rubio miel",
    })
    assert attrs == {"Color": "Castaño"}


def test_color_normalization_keeps_applicable_mecha_details():
    attrs = normalize_attributes({
        "Color": "Mechas",
        "Tonos de las mechas": "Rubio miel; Cobrizo",
        "Color predominante": "Rubio miel",
    })
    assert attrs["Color"] == "Mechas"
    assert attrs["Tonos de las mechas"] == "Rubio miel; Cobrizo"
    assert attrs["Color predominante"] == "Rubio miel"


def test_legacy_back_direction_is_renamed_to_back():
    attrs = normalize_attributes({"Dirección de la caída": "Hacia atrás (por detrás)"})
    assert attrs["Dirección de la caída"] == "Por la espalda"


def test_hair_fall_direction_can_combine_front_side_and_back():
    attrs = normalize_attributes({
        "Dirección de la caída": (
            "Por delante · lado izquierdo de la imagen; Por la espalda"
        )
    })
    assert attrs["Dirección de la caída"] == (
        "Por delante · lado izquierdo de la imagen; Por la espalda"
    )


def test_legacy_front_side_and_back_description_migrates_to_multiple_choices():
    attrs = normalize_attributes({
        "Dirección de la caída": (
            "La parte delantera cae por la derecha y el resto por la espalda"
        )
    })
    assert attrs["Dirección de la caída"] == (
        "Por delante · lado derecho de la imagen; Por la espalda"
    )


def test_multiple_exact_hair_fall_locations_are_preserved():
    value = "Sobre el hombro izquierdo de la imagen; Por la espalda"
    attrs = normalize_attributes({"Peinado": "Suelto", "Ubicación exacta de la caída": value})
    assert attrs["Ubicación exacta de la caída"] == value

# Regression coverage for combined hair-fall locations and the renamed back direction.
