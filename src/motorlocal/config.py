from pathlib import Path
import os
def data_root():
    base=Path(os.environ.get("LOCALAPPDATA",Path.home())) if os.name=="nt" else Path.home()/".local/share"
    return base/"MotorLocal"/"Datos"
def ensure_data_layout(root=None):
    root=Path(root or data_root())
    for p in ["BaseDatos/modulos","BibliotecaVisual/Originales","BibliotecaVisual/Miniaturas","BibliotecaVisual/Recortes/Pelo","BibliotecaVisual/Mascaras","BibliotecaVisual/Temporales","CopiasSeguridad","Configuracion"]: (root/p).mkdir(parents=True,exist_ok=True)
    return root
