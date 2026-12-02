from motorlocal.config import ensure_data_layout
from motorlocal.infrastructure.database.manager import DatabaseManager
def test_module_created_on_demand(tmp_path):
 root=ensure_data_layout(tmp_path/"data"); db=DatabaseManager(root); assert not (root/"BaseDatos/modulos/pelo.db").exists(); db.module("pelo"); assert (root/"BaseDatos/modulos/pelo.db").exists(); db.close()
