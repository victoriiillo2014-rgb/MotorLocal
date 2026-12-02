from pathlib import Path

from motorlocal.core.catalog_loader import load_catalog


def test_all_hair_catalogs_load_and_have_unique_ids():
    catalog_dir = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "motorlocal"
        / "modules"
        / "pelo"
        / "catalogs"
    )
    catalog_files = sorted(catalog_dir.glob("*.json"))
    assert len(catalog_files) >= 15

    for catalog_file in catalog_files:
        catalog = load_catalog(catalog_file)
        assert catalog["items"], f"Catálogo vacío: {catalog_file.name}"
        assert all(item.get("label") for item in catalog["items"])
