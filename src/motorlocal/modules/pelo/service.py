import json
from uuid import uuid4


class HairService:
    def __init__(self, db):
        self.db = db
        # Migración segura para bases pelo.db ya creadas por la primera versión.
        columns = {row["name"] for row in self.db.execute("PRAGMA table_info(hair_references)").fetchall()}
        if "mask_path" not in columns:
            self.db.execute("ALTER TABLE hair_references ADD COLUMN mask_path TEXT")
        if "crop_path" not in columns:
            self.db.execute("ALTER TABLE hair_references ADD COLUMN crop_path TEXT")
        self.db.commit()

    def save(self, image_id, attributes, notes="", mask_path=None, crop_path=None):
        reference_id = uuid4().hex
        self.db.execute(
            "INSERT INTO hair_references(reference_id,image_id,attributes_json,notes,mask_path,crop_path) "
            "VALUES(?,?,?,?,?,?)",
            (
                reference_id,
                image_id,
                json.dumps(attributes, ensure_ascii=False),
                notes,
                mask_path,
                crop_path,
            ),
        )
        self.db.commit()
        return reference_id

    def list(self):
        return self.db.execute(
            "SELECT * FROM hair_references ORDER BY created_at DESC"
        ).fetchall()
