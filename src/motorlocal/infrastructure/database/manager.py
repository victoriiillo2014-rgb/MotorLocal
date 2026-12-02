import sqlite3
from pathlib import Path
class DatabaseManager:
 def __init__(self,root):
  self.dir=Path(root)/"BaseDatos"; (self.dir/"modulos").mkdir(parents=True,exist_ok=True); self.conns={}; self.central_path=self.dir/"motor_central.db"; self._init_central()
 def _connect(self,p):
  c=sqlite3.connect(p,timeout=15); c.row_factory=sqlite3.Row; c.execute("PRAGMA foreign_keys=ON"); c.execute("PRAGMA busy_timeout=15000"); return c
 def _init_central(self):
  with self._connect(self.central_path) as c:
   c.executescript("CREATE TABLE IF NOT EXISTS schema_version(version INTEGER NOT NULL); CREATE TABLE IF NOT EXISTS modules(module_id TEXT PRIMARY KEY,name TEXT,version TEXT,database_file TEXT,enabled INTEGER DEFAULT 1); CREATE TABLE IF NOT EXISTS images(image_id TEXT PRIMARY KEY,sha256 TEXT UNIQUE,original_name TEXT,relative_path TEXT,file_size INTEGER,width INTEGER,height INTEGER,imported_at TEXT DEFAULT CURRENT_TIMESTAMP);")
   if not c.execute("SELECT 1 FROM schema_version LIMIT 1").fetchone(): c.execute("INSERT INTO schema_version VALUES(1)")
   c.execute("INSERT OR IGNORE INTO modules VALUES('pelo','Pelo','0.1.0','modulos/pelo.db',1)")
 def central(self):
  if "central" not in self.conns: self.conns["central"]=self._connect(self.central_path)
  return self.conns["central"]
 def module(self,module_id):
  row=self.central().execute("SELECT database_file,enabled FROM modules WHERE module_id=?",(module_id,)).fetchone()
  if not row or not row["enabled"]: raise ValueError(f"Módulo no disponible: {module_id}")
  if module_id not in self.conns:
   p=self.dir/row["database_file"]; p.parent.mkdir(parents=True,exist_ok=True); c=self._connect(p); self.conns[module_id]=c
   if module_id=="pelo":
    c.executescript("CREATE TABLE IF NOT EXISTS schema_version(version INTEGER NOT NULL); CREATE TABLE IF NOT EXISTS hair_references(reference_id TEXT PRIMARY KEY,image_id TEXT NOT NULL,attributes_json TEXT NOT NULL,notes TEXT DEFAULT '',created_at TEXT DEFAULT CURRENT_TIMESTAMP); CREATE INDEX IF NOT EXISTS idx_hair_image ON hair_references(image_id);")
    if not c.execute("SELECT 1 FROM schema_version LIMIT 1").fetchone(): c.execute("INSERT INTO schema_version VALUES(1)")
  return self.conns[module_id]
 def close(self):
  for c in self.conns.values(): c.close()
  self.conns.clear()
