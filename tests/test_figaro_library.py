from pathlib import Path
import json

from motorlocal.core.figaro_library import (
    discover_figaro_library,
    inspect_figaro_library,
    FIGARO_CLASSES,
)


def _make_split(root: Path, name: str, count: int = 2):
    split = root / name
    for folder in ("Originales", "Mascaras", "Etiquetas", "Metadatos"):
        (split / folder).mkdir(parents=True)
    records = []
    labels = []
    for index in range(count):
        stem = f"{name.lower()}_{index:05d}"
        image = split / "Originales" / f"{stem}.png"
        mask = split / "Mascaras" / f"{stem}.png"
        image.write_bytes(b"image")
        mask.write_bytes(b"mask")
        records.append({
            "id": stem, "image": f"Originales/{image.name}",
            "mask": f"Mascaras/{mask.name}", "label": index,
        })
        labels.append({"id": stem, "label": index})
    (split / "Metadatos" / "manifest.json").write_text(json.dumps({
        "library": "Figaro1K", "mask_field_selected": True,
    }), encoding="utf-8")
    (split / "Metadatos" / "registros.jsonl").write_text(
        "".join(json.dumps(item) + "\n" for item in records), encoding="utf-8"
    )
    (split / "Etiquetas" / "etiquetas.jsonl").write_text(
        "".join(json.dumps(item) + "\n" for item in labels), encoding="utf-8"
    )
    return split


def test_reads_train_and_test_without_modifying_library(tmp_path):
    root = tmp_path / "Figaro1K"
    root.mkdir()
    _make_split(root, "Train", 3)
    _make_split(root, "Test", 2)
    report = inspect_figaro_library(root)
    assert report.records == 5
    assert report.images_found == 5
    assert report.masks_found == 5
    assert report.is_valid
    assert (root / "Train" / "Originales" / "train_00000.png").read_bytes() == b"image"


def test_reports_missing_images_and_masks(tmp_path):
    root = tmp_path / "Figaro1K"
    root.mkdir()
    split = _make_split(root, "Train", 1)
    (split / "Originales" / "train_00000.png").unlink()
    (split / "Mascaras" / "train_00000.png").unlink()
    report = inspect_figaro_library(root)
    assert report.splits[0].missing_images == 1
    assert report.splits[0].missing_masks == 1
    assert not report.is_valid


def test_discovery_finds_library_next_to_app_data_folder(tmp_path):
    app = tmp_path / "MotorLocal"
    data = app / "Datos"
    data.mkdir(parents=True)
    figaro = app / "Figaro1K"
    figaro.mkdir()
    _make_split(figaro, "Train", 1)
    assert discover_figaro_library(data) == figaro.resolve()


def test_class_labels_are_preserved_and_named():
    assert FIGARO_CLASSES[0] == "Liso"
    assert FIGARO_CLASSES[6] == "Pelo corto masculino"
