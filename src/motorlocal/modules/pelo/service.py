import json
from uuid import uuid4

from motorlocal.core.hair_rules import normalize_attributes


class HairService:
    def __init__(self, db):
        self.db = db
        # Migraciones seguras para bases pelo.db ya existentes.
        columns = {row["name"] for row in self.db.execute("PRAGMA table_info(hair_references)").fetchall()}
        if "mask_path" not in columns:
            self.db.execute("ALTER TABLE hair_references ADD COLUMN mask_path TEXT")
        if "crop_path" not in columns:
            self.db.execute("ALTER TABLE hair_references ADD COLUMN crop_path TEXT")
        if "source_sha256" not in columns:
            self.db.execute("ALTER TABLE hair_references ADD COLUMN source_sha256 TEXT")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS hair_exam_feedback (
                feedback_id TEXT PRIMARY KEY,
                exam_id TEXT NOT NULL,
                crop_path TEXT NOT NULL,
                reference_id TEXT,
                field_name TEXT NOT NULL,
                predicted_value TEXT NOT NULL DEFAULT '',
                accepted_values_json TEXT NOT NULL DEFAULT '[]',
                corrected_value TEXT NOT NULL DEFAULT '',
                verdict TEXT NOT NULL CHECK(verdict IN
                    ('correct', 'partial', 'wrong', 'unknown')),
                confirmed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_hair_feedback_reference
                ON hair_exam_feedback(reference_id);
            CREATE INDEX IF NOT EXISTS idx_hair_feedback_exam
                ON hair_exam_feedback(exam_id);
        """)
        self.db.commit()

    def save(self, image_id, attributes, notes="", mask_path=None, crop_path=None, source_sha256=None):
        attributes = normalize_attributes(attributes)
        if not attributes:
            raise ValueError("No hay características coherentes para guardar.")
        reference_id = uuid4().hex
        self.db.execute(
            "INSERT INTO hair_references(reference_id,image_id,attributes_json,notes,mask_path,crop_path,source_sha256) "
            "VALUES(?,?,?,?,?,?,?)",
            (
                reference_id,
                image_id,
                json.dumps(attributes, ensure_ascii=False),
                notes,
                mask_path,
                crop_path,
                source_sha256,
            ),
        )
        self.db.commit()
        return reference_id

    def update(self, reference_id, attributes, notes="", mask_path=None, crop_path=None):
        """Actualiza una referencia existente sin perder su identidad ni feedback asociado."""
        attributes = normalize_attributes(attributes)
        if not attributes:
            raise ValueError("No hay características coherentes para guardar.")
        cursor = self.db.execute(
            "UPDATE hair_references SET attributes_json=?, notes=?, mask_path=?, crop_path=? "
            "WHERE reference_id=?",
            (
                json.dumps(attributes, ensure_ascii=False),
                notes,
                mask_path,
                crop_path,
                reference_id,
            ),
        )
        if cursor.rowcount != 1:
            raise ValueError("No se encontró la referencia de Pelo que se quería actualizar.")
        self.db.commit()
        return reference_id

    def save_exam_feedback(self, exam_id, crop_path, entries):
        """Guarda únicamente correcciones confirmadas por la persona usuaria."""
        saved = 0
        for entry in entries:
            verdict = entry.get("verdict")
            if verdict not in {"correct", "partial", "wrong", "unknown"}:
                continue
            self.db.execute(
                """INSERT INTO hair_exam_feedback
                   (feedback_id, exam_id, crop_path, reference_id, field_name,
                    predicted_value, accepted_values_json, corrected_value, verdict)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    uuid4().hex,
                    exam_id,
                    str(crop_path),
                    entry.get("reference_id"),
                    entry["field_name"],
                    entry.get("predicted_value", ""),
                    json.dumps(entry.get("accepted_values", []), ensure_ascii=False),
                    entry.get("corrected_value", ""),
                    verdict,
                ),
            )
            saved += 1
        self.db.commit()
        return saved

    def save_learning_example(self, exam_id, crop_path, entries, source_sha256=None):
        """Añade el recorte examinado como ejemplo nuevo con etiquetas confirmadas."""
        attributes = {}
        for entry in entries:
            verdict = entry.get("verdict")
            if verdict not in {"correct", "partial", "wrong"}:
                continue
            corrected = str(entry.get("corrected_value", "")).strip()
            accepted = [
                str(value).strip() for value in entry.get("accepted_values", [])
                if str(value).strip().casefold() not in {
                    "no identificado", "no identificada",
                    "no especificado", "no especificada",
                }
            ]
            predicted = str(entry.get("predicted_value", "")).strip()
            if verdict == "partial" and (accepted or corrected):
                # Conserva lo acertado y añade la opción correcta elegida
                # en el desplegable, sin perder ninguno de los dos datos.
                values = list(accepted)
                if corrected and corrected.casefold() not in {
                    "no identificado", "no identificada",
                    "no especificado", "no especificada",
                } and corrected.casefold() not in {v.casefold() for v in values}:
                    values.append(corrected)
                attributes[entry["field_name"]] = "; ".join(values)
            elif corrected and corrected.casefold() not in {
                "no identificado", "no identificada",
                "no especificado", "no especificada",
            }:
                attributes[entry["field_name"]] = corrected
            elif accepted:
                attributes[entry["field_name"]] = "; ".join(accepted)
            elif verdict == "correct" and predicted.casefold() not in {
                "", "no identificado", "no identificada",
                "no especificado", "no especificada",
            }:
                attributes[entry["field_name"]] = predicted
        attributes = normalize_attributes(attributes)
        if not attributes:
            return None
        return self.save(
            image_id=exam_id,
            attributes=attributes,
            notes="Ejemplo de aprendizaje confirmado en examen local",
            mask_path=None,
            crop_path=str(crop_path),
            source_sha256=source_sha256,
        )

    def feedback_count_for_reference(self, reference_id):
        row = self.db.execute(
            "SELECT COUNT(*) AS total FROM hair_exam_feedback WHERE reference_id=?",
            (reference_id,),
        ).fetchone()
        return int(row["total"] if row else 0)

    def list(self):
        return self.db.execute(
            "SELECT * FROM hair_references ORDER BY created_at DESC"
        ).fetchall()
