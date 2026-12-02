from pathlib import Path
import shutil
from uuid import uuid4
from PIL import Image,ImageOps
from motorlocal.core.image_hash import sha256_file
EXT={".jpg",".jpeg",".png",".bmp",".webp",".tif",".tiff"}
class ImageImporter:
 def __init__(self,root,db):
  self.root=Path(root); self.db=db; self.orig=self.root/"BibliotecaVisual/Originales"; self.thumbs=self.root/"BibliotecaVisual/Miniaturas"; self.orig.mkdir(parents=True,exist_ok=True); self.thumbs.mkdir(parents=True,exist_ok=True)
 def import_image(self,source):
  source=Path(source)
  if source.suffix.lower() not in EXT: raise ValueError("Formato de imagen no admitido")
  digest=sha256_file(source); row=self.db.execute("SELECT image_id FROM images WHERE sha256=?",(digest,)).fetchone()
  if row: return row["image_id"],False
  with Image.open(source) as im:
   im=ImageOps.exif_transpose(im); w,h=im.size; iid=uuid4().hex; target=self.orig/(iid+source.suffix.lower()); shutil.copyfile(source,target); thumb=im.copy(); thumb.thumbnail((320,320)); thumb.convert("RGB").save(self.thumbs/(iid+".jpg"),quality=85)
  rel=target.relative_to(self.root).as_posix(); self.db.execute("INSERT INTO images(image_id,sha256,original_name,relative_path,file_size,width,height) VALUES(?,?,?,?,?,?,?)",(iid,digest,source.name,rel,target.stat().st_size,w,h)); self.db.commit(); return iid,True
