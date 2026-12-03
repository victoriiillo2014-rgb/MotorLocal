import json
import sqlite3

from motorlocal.modules.pelo.service import HairService


def _service():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute(
        """CREATE TABLE hair_references (
            reference_id TEXT PRIMARY KEY,
            image_id TEXT NOT NULL,
            attributes_json TEXT NOT NULL,
            notes TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )"""
    )
    return db, HairService(db)


def test_partial_feedback_is_saved_without_overwriting_reference():
    db, service = _service()
    original_id = service.save(
        "photo-1", {"Color": "Castaño; Rosa"}, "Ficha original",
        "mask.png", "crop.png",
    )
    entries = [{
        "field_name": "Color",
        "predicted_value": "Castaño; Rosa",
        "accepted_values": ["Castaño"],
        "corrected_value": "Castaño únicamente",
        "verdict": "partial",
        "reference_id": original_id,
    }]

    assert service.save_exam_feedback("exam-1", "exam-crop.png", entries) == 1
    feedback = db.execute(
        "SELECT * FROM hair_exam_feedback"
    ).fetchone()
    assert feedback["reference_id"] == original_id
    assert feedback["verdict"] == "partial"
    assert json.loads(feedback["accepted_values_json"]) == ["Castaño"]
    original = db.execute(
        "SELECT attributes_json FROM hair_references WHERE reference_id=?",
        (original_id,),
    ).fetchone()
    assert json.loads(original["attributes_json"])["Color"] == "Castaño; Rosa"


def test_confirmed_correction_can_become_a_separate_learning_example():
    _db, service = _service()
    entries = [{
        "field_name": "Color",
        "predicted_value": "Castaño; Rosa",
        "accepted_values": ["Castaño"],
        "corrected_value": "Rubio",
        "verdict": "partial",
    }, {
        "field_name": "Textura",
        "predicted_value": "No identificado",
        "accepted_values": [],
        "corrected_value": "",
        "verdict": "unknown",
    }]

    learning_id = service.save_learning_example(
        "exam-2", "exam-crop-2.png", entries
    )
    assert learning_id
    row = service.db.execute(
        "SELECT attributes_json, crop_path, notes FROM hair_references WHERE reference_id=?",
        (learning_id,),
    ).fetchone()
    assert json.loads(row["attributes_json"]) == {
        "Color": "Castaño; Rubio"
    }
    assert row["crop_path"] == "exam-crop-2.png"
    assert "aprendizaje confirmado" in row["notes"]


def test_unconfirmed_or_unknown_only_feedback_does_not_create_learning_example():
    _db, service = _service()
    entries = [{
        "field_name": "Color",
        "predicted_value": "No identificado",
        "accepted_values": [],
        "corrected_value": "",
        "verdict": "unknown",
    }]
    assert service.save_learning_example(
        "exam-3", "exam-crop-3.png", entries
    ) is None


def test_unknown_prediction_is_never_saved_as_a_learning_label():
    _db, service = _service()
    entries = [{
        "field_name": "Color",
        "predicted_value": "No identificado",
        "accepted_values": ["No identificado"],
        "corrected_value": "No identificado",
        "verdict": "correct",
    }]
    assert service.save_learning_example(
        "exam-4", "exam-crop-4.png", entries
    ) is None

def test_updating_existing_reference_preserves_its_id_and_feedback():
    db, service = _service()
    reference_id = service.save(
        "photo-2", {"Color": "Castaño", "Textura": "Liso"},
        "Notas originales", "old-mask.png", "old-crop.png",
    )
    service.save_exam_feedback("exam-5", "exam-crop.png", [{
        "field_name": "Color",
        "predicted_value": "Castaño",
        "accepted_values": ["Castaño"],
        "corrected_value": "Castaño",
        "verdict": "correct",
        "reference_id": reference_id,
    }])

    returned_id = service.update(
        reference_id, {"Color": "Rubio", "Textura": "Ondulado"},
        "Notas revisadas", "new-mask.png", "new-crop.png",
    )

    assert returned_id == reference_id
    rows = db.execute("SELECT * FROM hair_references").fetchall()
    assert len(rows) == 1
    updated = rows[0]
    assert updated["reference_id"] == reference_id
    assert json.loads(updated["attributes_json"]) == {
        "Color": "Rubio", "Textura": "Ondulado"
    }
    assert updated["notes"] == "Notas revisadas"
    assert updated["mask_path"] == "new-mask.png"
    assert updated["crop_path"] == "new-crop.png"
    feedback = db.execute(
        "SELECT reference_id FROM hair_exam_feedback"
    ).fetchone()
    assert feedback["reference_id"] == reference_id

