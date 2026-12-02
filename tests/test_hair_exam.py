from pathlib import Path
import json

import pytest
from PIL import Image, ImageDraw

from motorlocal.core.hair_exam import LocalExamError, exam_from_references


def test_local_exam_returns_estimated_attributes_without_duplicate_status(tmp_path: Path):
    reference = tmp_path / "reference.png"
    selected = tmp_path / "selected.png"
    Image.new("RGB", (80, 80), (80, 30, 20)).save(reference)
    Image.new("RGB", (80, 80), (80, 30, 20)).save(selected)
    result = exam_from_references(selected, [
        {"path": str(reference), "attributes": {"Color": "Castaño", "Textura": "Ondulado"}}
    ])
    assert "Castaño" in result
    assert "Ondulado" in result
    assert "ya estaba guardada" in result.lower()
    assert "duplicada" not in result.lower()


def test_local_exam_requires_classified_references(tmp_path: Path):
    selected = tmp_path / "selected.png"
    Image.new("RGB", (20, 20), "black").save(selected)
    with pytest.raises(LocalExamError, match="no hay fichas"):
        exam_from_references(selected, [])
