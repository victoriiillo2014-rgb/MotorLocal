import json
from uuid import uuid4
class HairService:
 def __init__(self,db): self.db=db
 def save(self,image_id,attributes,notes=""):
  rid=uuid4().hex; self.db.execute("INSERT INTO hair_references(reference_id,image_id,attributes_json,notes) VALUES(?,?,?,?)",(rid,image_id,json.dumps(attributes,ensure_ascii=False),notes)); self.db.commit(); return rid
 def list(self): return self.db.execute("SELECT * FROM hair_references ORDER BY created_at DESC").fetchall()
