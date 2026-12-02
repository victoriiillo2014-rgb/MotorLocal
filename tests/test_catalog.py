import json,pytest
from motorlocal.core.catalog_loader import load_catalog,CatalogError
def test_catalog(tmp_path):
 p=tmp_path/"c.json"; p.write_text(json.dumps({"catalog_id":"c","items":[{"id":"a","label":"A"}]})); assert load_catalog(p)["catalog_id"]=="c"
def test_duplicate_id(tmp_path):
 p=tmp_path/"c.json"; p.write_text(json.dumps({"catalog_id":"c","items":[{"id":"a","label":"A"},{"id":"a","label":"B"}]}));
 with pytest.raises(CatalogError): load_catalog(p)
