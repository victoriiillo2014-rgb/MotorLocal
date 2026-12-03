from pathlib import Path

from motorlocal.config import ensure_data_layout


def test_ensure_data_layout_migrates_previous_library_without_losing_files(tmp_path, monkeypatch):
    local = tmp_path / "LocalAppData"
    previous = local / "MotorLocal" / "Datos"
    old_photo = previous / "BibliotecaVisual" / "Originales" / "foto.png"
    old_photo.parent.mkdir(parents=True)
    old_photo.write_bytes(b"foto antigua")
    old_database = previous / "BaseDatos" / "motor_central.db"
    old_database.parent.mkdir(parents=True)
    old_database.write_bytes(b"base antigua")
    monkeypatch.setenv("LOCALAPPDATA", str(local))

    destination = tmp_path / "MotorLocal" / "Datos"
    result = ensure_data_layout(destination)

    assert result == destination.resolve()
    assert (destination / "BibliotecaVisual" / "Originales" / "foto.png").read_bytes() == b"foto antigua"
    assert (destination / "BaseDatos" / "motor_central.db").read_bytes() == b"base antigua"
    assert not old_photo.exists()
    assert not old_database.exists()


def test_ensure_data_layout_never_overwrites_new_data_during_migration(tmp_path, monkeypatch):
    local = tmp_path / "LocalAppData"
    previous = local / "MotorLocal" / "Datos"
    old_file = previous / "BibliotecaVisual" / "Originales" / "foto.png"
    old_file.parent.mkdir(parents=True)
    old_file.write_bytes(b"foto anterior")
    monkeypatch.setenv("LOCALAPPDATA", str(local))

    destination = tmp_path / "MotorLocal" / "Datos"
    current_file = destination / "BibliotecaVisual" / "Originales" / "foto.png"
    current_file.parent.mkdir(parents=True)
    current_file.write_bytes(b"foto nueva")

    ensure_data_layout(destination)

    assert current_file.read_bytes() == b"foto nueva"
    conflict_copy = destination / "CopiasSeguridad" / "Migracion_conflictos" / "BibliotecaVisual" / "Originales" / "foto.png"
    assert conflict_copy.read_bytes() == b"foto anterior"
    assert not old_file.exists()


def test_ensure_data_layout_creates_required_motorlocal_folders(tmp_path, monkeypatch):
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    root = tmp_path / "MotorLocal" / "Datos"

    ensure_data_layout(root)

    for relative in (
        "BaseDatos/modulos",
        "BibliotecaVisual/Originales",
        "BibliotecaVisual/Miniaturas",
        "BibliotecaVisual/Recortes/Pelo",
        "BibliotecaVisual/Mascaras",
        "BibliotecaVisual/Temporales",
        "CopiasSeguridad",
        "Configuracion",
        "Actualizador",
    ):
        assert (root / relative).is_dir()
