from pathlib import Path
class VisualLibrary:
 def __init__(self,root,db): self.root=Path(root); self.db=db
 def list_images(self): return self.db.execute("SELECT image_id,original_name,relative_path,width,height FROM images ORDER BY imported_at DESC").fetchall()
 def thumbnail(self,iid): return self.root/"BibliotecaVisual/Miniaturas"/(iid+".jpg")
