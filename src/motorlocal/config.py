from pathlib import Path
import os
import shutil
import sys


def data_root():
    """Mantiene todos los datos de usuario dentro de la carpeta de MotorLocal."""
    if getattr(sys, "frozen", False):
        app_dir = Path(sys.executable).resolve().parent
    else:
        app_dir = Path(__file__).resolve().parents[2]
    return app_dir / "Datos"


def _migrate_previous_data(destination):
    """Mueve la biblioteca antigua desde LOCALAPPDATA sin descartar archivos."""
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        return
    previous = Path(local) / "MotorLocal" / "Datos"
    destination = Path(destination)
    if not previous.is_dir() or previous.resolve() == destination.resolve():
        return

    destination.mkdir(parents=True, exist_ok=True)
    conflicts = destination / "CopiasSeguridad" / "Migracion_conflictos"
    for source in list(previous.rglob("*")):
        if not source.is_file():
            continue
        relative = source.relative_to(previous)
        target = destination / relative
        if target.exists():
            # No sobrescribir datos nuevos: conservar el archivo antiguo
            # dentro de la propia carpeta de MotorLocal.
            target = conflicts / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            shutil.move(str(source), str(target))

    # Elimina únicamente carpetas ya vacías; no borra archivos.
    for folder in sorted(previous.rglob("*"), key=lambda item: len(item.parts), reverse=True):
        if folder.is_dir():
            try:
                folder.rmdir()
            except OSError:
                pass
    try:
        previous.rmdir()
    except OSError:
        pass


def ensure_data_layout(root=None):
    root = Path(root or data_root()).resolve()
    root.mkdir(parents=True, exist_ok=True)
    _migrate_previous_data(root)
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
