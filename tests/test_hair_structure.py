from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from motorlocal.core.hair_structure import describe_hair_mask, structure_similarity


def _save_mask(path: Path, shape: str):
    image = Image.new("RGBA", (80, 80), (80, 40, 20, 0))
    draw = ImageDraw.Draw(image)
    if shape == "vertical":
        draw.rounded_rectangle((29, 5, 50, 74), radius=9, fill=(80, 40, 20, 255))
    elif shape == "horizontal":
        draw.rounded_rectangle((5, 29, 74, 50), radius=9, fill=(80, 40, 20, 255))
    elif shape == "rectangle":
        draw.rectangle((0, 0, 79, 79), fill=(80, 40, 20, 255))
    image.save(path)


def test_mask_descriptor_distinguishes_vertical_and_horizontal_silhouettes(tmp_path: Path):
    vertical = tmp_path / "vertical.png"
    horizontal = tmp_path / "horizontal.png"
    _save_mask(vertical, "vertical")
    _save_mask(horizontal, "horizontal")

    first = describe_hair_mask(vertical)
    second = describe_hair_mask(horizontal)

    assert first["aspect_ratio"] < 1
    assert second["aspect_ratio"] > 1
    assert structure_similarity(first["vector"], second["vector"]) < 0.8


def test_mask_descriptor_flags_rectangular_selection_as_non_segmented(tmp_path: Path):
    path = tmp_path / "rectangle.png"
    _save_mask(path, "rectangle")

    result = describe_hair_mask(path)

    assert result["rectangular_selection"] is True
    assert result["alpha_coverage"] == 1.0


def test_mask_descriptor_reports_partial_contour_and_bounds(tmp_path: Path):
    path = tmp_path / "vertical.png"
    _save_mask(path, "vertical")

    result = describe_hair_mask(path)

    assert result["rectangular_selection"] is False
    assert result["hair_bounds"]["top_percent"] > 0
    assert result["hair_bounds"]["bottom_percent"] < 100
    assert np.isfinite(result["vector"]).all()
