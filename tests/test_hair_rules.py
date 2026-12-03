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
    assert attrs["Coleta"] == "Coleta alta"
    assert attrs["Peinado"] == "Recogido"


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
