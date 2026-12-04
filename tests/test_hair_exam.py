from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from motorlocal.core.hair_exam import (
    LocalExamError,
    _feature_vector,
    _similarity,
    exam_from_references,
    exclude_same_source_references,
)


def _hair_crop(path: Path, color):
    image = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
    # Un mechón compacto con fondo transparente: solo cuenta el pelo.
    for x in range(25, 75):
        for y in range(10, 90):
            image.putpixel((x, y), (*color, 255))
    image.save(path)


def test_identical_masked_hair_crop_returns_classified_attributes(tmp_path: Path):
    reference = tmp_path / "reference.png"
    selected = tmp_path / "selected.png"
    _hair_crop(reference, (80, 30, 20))
    _hair_crop(selected, (80, 30, 20))

    result = exam_from_references(selected, [
        {"path": str(reference), "attributes": {"Color": "Castaño", "Textura": "Ondulado"}}
    ])
    assert "Castaño" in result
    assert "Ondulado" in result
    assert "SIN COINCIDENCIA FIABLE" not in result


def test_pink_hair_does_not_get_misreported_as_brown(tmp_path: Path):
    reference = tmp_path / "brown.png"
    selected = tmp_path / "pink.png"
    _hair_crop(reference, (80, 30, 20))
    _hair_crop(selected, (235, 70, 160))

    result = exam_from_references(selected, [
        {"path": str(reference), "attributes": {"Color": "Castaño oscuro"}}
    ])
    assert "NO SE PUEDE IDENTIFICAR CON SEGURIDAD" in result
    assert "Castaño oscuro" not in result
    assert "No identificado" in result
    assert "No se han generado características por aproximación" in result


def test_requires_classified_references(tmp_path: Path):
    selected = tmp_path / "selected.png"
    _hair_crop(selected, (80, 30, 20))
    with pytest.raises(LocalExamError, match="no hay fichas"):
        exam_from_references(selected, [])


def test_similarity_is_lower_for_distinct_hair_colors(tmp_path: Path):
    brown = tmp_path / "brown.png"
    pink = tmp_path / "pink.png"
    _hair_crop(brown, (80, 30, 20))
    _hair_crop(pink, (235, 70, 160))
    assert _similarity(_feature_vector(brown), _feature_vector(pink)) < 0.82



def test_unknown_attributes_are_reported_instead_of_guessed(tmp_path: Path):
    reference = tmp_path / "reference.png"
    selected = tmp_path / "selected.png"
    _hair_crop(reference, (80, 30, 20))
    _hair_crop(selected, (80, 30, 20))

    result = exam_from_references(selected, [
        {"path": str(reference), "attributes": {"Color": "Castaño"}}
    ])
    assert "• Color: Castaño" in result
    assert "• Textura: No identificado" in result
    assert "• Longitud: No identificado" in result


def test_attributes_are_compared_independently_across_reference_cards(tmp_path: Path):
    first = tmp_path / "first.png"
    second = tmp_path / "second.png"
    selected = tmp_path / "selected.png"
    _hair_crop(first, (80, 30, 20))
    _hair_crop(second, (80, 30, 20))
    _hair_crop(selected, (80, 30, 20))

    result = exam_from_references(selected, [
        {"path": str(first), "attributes": {"Color": "Castaño"}},
        {"path": str(second), "attributes": {"Textura": "Ondulado"}},
    ])
    assert "• Color: Castaño" in result
    assert "• Textura: Ondulado" in result
    assert "contrastado por separado" in result


def test_close_conflicting_references_force_attribute_abstention(tmp_path: Path):
    first = tmp_path / "first.png"
    second = tmp_path / "second.png"
    selected = tmp_path / "selected.png"
    _hair_crop(first, (80, 30, 20))
    _hair_crop(second, (80, 30, 20))
    _hair_crop(selected, (80, 30, 20))

    result = exam_from_references(selected, [
        {"path": str(first), "attributes": {"Color": "Castaño"}},
        {"path": str(second), "attributes": {"Color": "Rosa"}},
    ])
    assert "• Color: No identificado" in result


@pytest.mark.parametrize(
    ("color", "label"),
    [
        ((15, 15, 15), "Negro"),
        ((128, 128, 128), "Gris"),
        ((245, 245, 245), "Blanco"),
    ],
)
def test_achromatic_hair_matches_same_achromatic_reference(tmp_path: Path, color, label):
    reference = tmp_path / "reference.png"
    selected = tmp_path / "selected.png"
    _hair_crop(reference, color)
    _hair_crop(selected, color)

    result = exam_from_references(selected, [
        {"path": str(reference), "attributes": {"Color": label}}
    ])
    assert f"• Color: {label}" in result
    assert "NO SE PUEDE IDENTIFICAR CON SEGURIDAD" not in result



def test_blind_exam_excludes_reference_from_the_exact_same_source_photo():
    references = [
        {"reference_id": "same", "source_sha256": "abc", "attributes": {"Color": "Negro"}},
        {"reference_id": "other", "source_sha256": "def", "attributes": {"Color": "Castaño"}},
        {"reference_id": "legacy", "source_sha256": None, "attributes": {"Color": "Rubio"}},
    ]

    filtered = exclude_same_source_references(references, "abc")

    assert [item["reference_id"] for item in filtered] == ["other", "legacy"]


def test_blind_exam_keeps_all_references_when_source_fingerprint_is_unknown():
    references = [
        {"reference_id": "one", "source_sha256": "abc"},
        {"reference_id": "two", "source_sha256": "def"},
    ]

    assert exclude_same_source_references(references, None) == references
