from PIL import Image
from motorlocal.config import ensure_data_layout
from motorlocal.infrastructure.database.manager import DatabaseManager
from motorlocal.core.image_importer import ImageImporter
def test_duplicate_import(tmp_path):
 root=ensure_data_layout(tmp_path/"data"); db=DatabaseManager(root); p=tmp_path/"x.png"; Image.new("RGB",(20,15),"red").save(p); imp=ImageImporter(root,db.central()); iid,new=imp.import_image(p); iid2,new2=imp.import_image(p); assert new and not new2 and iid==iid2; db.close()
