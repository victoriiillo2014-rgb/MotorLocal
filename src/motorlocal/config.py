from pathlib import Path
import sys


def data_root():
    """Mantiene todos los datos de usuario dentro de la carpeta de MotorLocal."""
    if getattr(sys, "frozen", False):
        app_dir = Path(sys.executable).resolve().parent
    else:
        # src/motorlocal/config.py -> raíz del repositorio durante desarrollo.
        app_dir = Path(__file__).resolve().parents[2]
    return app_dir / "Datos"


def ensure_data_layout(root=None):
    root = Path(root or data_root()).resolve()
    folders = [
        "BaseDatos/modulos",
        "BibliotecaVisual/Originales",
        "BibliotecaVisual/Miniaturas",
        "BibliotecaVisual/Recortes/Pelo",
        "BibliotecaVisual/Mascaras",
        "BibliotecaVisual/Temporales",
        "CopiasSeguridad",
        "Configuracion",
        "Actualizador",
    ]
    for folder in folders:
        (root / folder).mkdir(parents=True, exist_ok=True)
    return root
