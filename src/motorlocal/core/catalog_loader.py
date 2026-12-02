import json
from pathlib import Path
class CatalogError(ValueError): pass
def load_catalog(path):
 p=Path(path)
 try: data=json.loads(p.read_text(encoding="utf-8"))
 except (OSError,json.JSONDecodeError) as e: raise CatalogError(f"Catálogo {p.name}: {e}") from e
 if not isinstance(data,dict) or not isinstance(data.get("items"),list) or not data.get("catalog_id"): raise CatalogError(f"Estructura inválida: {p.name}")
 seen=set()
 for x in data["items"]:
  if not isinstance(x,dict) or not x.get("id") or not x.get("label"): raise CatalogError(f"Elemento inválido: {p.name}")
  if x["id"] in seen: raise CatalogError(f"ID duplicado {x['id']} en {p.name}")
  seen.add(x["id"])
 return data
