from motorlocal.config import ensure_data_layout
from motorlocal.infrastructure.database.manager import DatabaseManager
from motorlocal.modules.pelo.service import HairService


def test_hair_reference_persists_mask_and_crop_paths(tmp_path):
    root = ensure_data_layout(tmp_path / "Datos")
    manager = DatabaseManager(root)
    db = manager.module("pelo")
    service = HairService(db)

    reference_id = service.save(
        "image-123",
        {"Color": "Castaño oscuro"},
        "prueba",
        "BibliotecaVisual/Mascaras/image-123_mask.png",
        "BibliotecaVisual/Recortes/Pelo/image-123_crop.png",
    )

    row = db.execute(
        "SELECT image_id, attributes_json, notes, mask_path, crop_path "
        "FROM hair_references WHERE reference_id=?",
        (reference_id,),
    ).fetchone()
    assert row["image_id"] == "image-123"
    assert row["mask_path"].startswith("BibliotecaVisual/Mascaras/")
    assert row["crop_path"].startswith("BibliotecaVisual/Recortes/Pelo/")
    manager.close()


def test_hair_service_migrates_existing_database(tmp_path):
    root = ensure_data_layout(tmp_path / "Datos")
    manager = DatabaseManager(root)
    db = manager.module("pelo")
    # Service performs a safe additive migration for existing installs.
    service = HairService(db)
    cols = {row["name"] for row in db.execute("PRAGMA table_info(hair_references)")}
    assert {"mask_path", "crop_path"} <= cols
    manager.close()
