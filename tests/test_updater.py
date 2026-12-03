from pathlib import Path
import hashlib
import zipfile

import pytest

from updater.actualizador import MANIFEST_URL, REPO, extract_verified_package, extract_updater_package, find_motor_executable, safe_path, validate_manifest


def sha(data):
    return hashlib.sha256(data).hexdigest()


def test_safe_path_normalizes_windows_manifest_separators():
    assert safe_path("_internal" + chr(92) + "python311.dll") == Path("_internal/python311.dll")


@pytest.mark.parametrize("value", [
    "../outside.txt", ".." + chr(92) + "outside.txt", "/absolute/file",
    "C:" + chr(92) + "Windows" + chr(92) + "system.ini",
    "Datos/motor_central.db", "datos/pelo.db", "BibliotecaVisual/foto.png",
])
def test_safe_path_rejects_traversal_absolute_and_user_data(value):
    with pytest.raises(RuntimeError):
        safe_path(value)


@pytest.mark.parametrize("value", [
    "_internal/numpy/lib/tests/data/sample.npy",
    "_internal/numpy/random/tests/data/sample.csv",
    "_internal/numpy.libs/libopenblas.dll",
])
def test_safe_path_allows_dependency_data_paths(value):
    assert safe_path(value) == Path(value)


def test_find_motor_executable_ignores_cambiador_and_data(tmp_path):
    (tmp_path / "Cambiador").mkdir()
    (tmp_path / "Cambiador" / "MotorLocal.exe").write_bytes(b"not motor")
    (tmp_path / "Datos").mkdir()
    (tmp_path / "Datos" / "MotorLocal.exe").write_bytes(b"not motor")
    real = tmp_path / "Instalacion" / "MotorLocal.exe"
    real.parent.mkdir()
    real.write_bytes(b"motor")
    assert find_motor_executable(tmp_path) == real.resolve()


def test_find_motor_executable_reports_ambiguous_installations(tmp_path):
    for folder in ("A", "B"):
        path = tmp_path / folder / "MotorLocal.exe"
        path.parent.mkdir()
        path.write_bytes(b"exe")
    with pytest.raises(RuntimeError, match="más de un MotorLocal.exe"):
        find_motor_executable(tmp_path)


def manifest(files):
    return {
        "repository": REPO, "commit": "abc123", "version": "abc123",
        "package": {"url": "https://example.test/MotorLocal.zip", "sha256": "a" * 64, "size": 123},
        "updater": {"url": "https://example.test/MotorLocal-Actualizador.exe", "sha256": "c" * 64, "size": 456, "commit": "abc123"},
        "files": files,
    }


def test_validate_manifest_rejects_missing_zip_metadata():
    with pytest.raises(RuntimeError, match="ZIP"):
        validate_manifest({"repository": REPO, "files": []})


def test_validate_manifest_rejects_protected_paths():
    with pytest.raises(RuntimeError, match="datos protegidos"):
        validate_manifest(manifest([{"path": "Datos/foto.jpg", "sha256": "b" * 64, "size": 1}]))


def test_validate_manifest_accepts_zip_and_file_hashes():
    package, files = validate_manifest(manifest([{"path": "MotorLocal.exe", "sha256": sha(b"exe"), "size": 3}]))
    assert package["url"].startswith("https://")
    assert files["MotorLocal.exe"][2] == 3

def test_validate_manifest_does_not_require_separate_updater_metadata():
    data = manifest([{"path": "Actualizador/MotorLocal-Actualizador.exe", "sha256": sha(b"updater"), "size": 7}])
    data.pop("updater")
    package, files = validate_manifest(data)
    assert package["url"].startswith("https://")
    assert "Actualizador/MotorLocal-Actualizador.exe" in files


def test_validate_manifest_ignores_legacy_updater_metadata():
    data = manifest([{"path": "MotorLocal.exe", "sha256": sha(b"exe"), "size": 3}])
    data["updater"] = {"url": "not-a-url", "sha256": "bad", "size": -1}
    package, files = validate_manifest(data)
    assert package["url"].startswith("https://")
    assert "MotorLocal.exe" in files


def test_extract_verified_package_checks_each_file(tmp_path):
    content = b"motor runtime"
    archive_path = tmp_path / "package.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("_internal/runtime.dll", content)
    files = {"_internal/runtime.dll": (Path("_internal/runtime.dll"), sha(content), len(content))}
    stage = tmp_path / "stage"
    extract_verified_package(archive_path, stage, files)
    assert (stage / "_internal/runtime.dll").read_bytes() == content


def test_extract_verified_package_rejects_corrupt_file(tmp_path):
    archive_path = tmp_path / "package.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("MotorLocal.exe", b"tampered")
    files = {"MotorLocal.exe": (Path("MotorLocal.exe"), sha(b"original"), 8)}
    with pytest.raises(RuntimeError, match="verificación"):
        extract_verified_package(archive_path, tmp_path / "stage", files)


def test_extract_verified_package_reports_expected_and_received_sizes(tmp_path):
    archive_path = tmp_path / "package.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("MotorLocal.exe", b"short")
    files = {"MotorLocal.exe": (Path("MotorLocal.exe"), sha(b"longer-content"), len(b"longer-content"))}
    with pytest.raises(RuntimeError, match="Tamaño esperado") as error:
        extract_verified_package(archive_path, tmp_path / "stage", files)
    assert "Tamaño indicado por el ZIP" in str(error.value)
    assert "MotorLocal.exe" in str(error.value)


def test_extract_verified_package_rejects_unlisted_file(tmp_path):
    archive_path = tmp_path / "package.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("MotorLocal.exe", b"motor")
        archive.writestr("extra.dll", b"extra")
    files = {"MotorLocal.exe": (Path("MotorLocal.exe"), sha(b"motor"), 5)}
    with pytest.raises(RuntimeError, match="no coincide"):
        extract_verified_package(archive_path, tmp_path / "stage", files)


def test_manifest_url_uses_distribution_branch():
    assert MANIFEST_URL == f"https://raw.githubusercontent.com/{REPO}/distribution/manifest.json"


def test_motor_update_excludes_the_entire_updater_folder():
    from updater.actualizador import select_files_for_mode

    files = {
        "MotorLocal.exe": (Path("MotorLocal.exe"), sha(b"motor"), 5),
        "Actualizador/MotorLocal-Actualizador.exe": (
            Path("Actualizador/MotorLocal-Actualizador.exe"), sha(b"updater"), 7
        ),
        "Actualizador/_internal/python.dll": (
            Path("Actualizador/_internal/python.dll"), sha(b"dll"), 3
        ),
    }
    selected = select_files_for_mode(files, "motor")
    assert set(selected) == {"MotorLocal.exe"}


def test_updater_only_mode_selects_the_complete_updater_folder():
    from updater.actualizador import select_files_for_mode

    files = {
        "MotorLocal.exe": (Path("MotorLocal.exe"), sha(b"motor"), 5),
        "Actualizador/MotorLocal-Actualizador.exe": (
            Path("Actualizador/MotorLocal-Actualizador.exe"), sha(b"updater"), 7
        ),
        "Actualizador/_internal/python.dll": (
            Path("Actualizador/_internal/python.dll"), sha(b"dll"), 3
        ),
    }
    selected = select_files_for_mode(files, "updater")
    assert set(selected) == {
        "Actualizador/MotorLocal-Actualizador.exe",
        "Actualizador/_internal/python.dll",
    }


def test_updater_only_mode_requires_the_executable_in_package():
    from updater.actualizador import select_files_for_mode

    with pytest.raises(RuntimeError, match="no contiene el actualizador"):
        select_files_for_mode({"MotorLocal.exe": (Path("MotorLocal.exe"), sha(b"motor"), 5)}, "updater")


def test_extract_updater_package_restores_portable_folder(tmp_path):
    archive_path = tmp_path / "updater.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("Actualizador/MotorLocal-Actualizador.exe", b"exe")
        archive.writestr("Actualizador/_internal/python.dll", b"dll")
    destination = tmp_path / "stage" / "Actualizador"
    extracted = extract_updater_package(archive_path, destination)
    assert extracted == destination
    assert (destination / "MotorLocal-Actualizador.exe").read_bytes() == b"exe"
    assert (destination / "_internal" / "python.dll").read_bytes() == b"dll"


def test_extract_updater_package_rejects_files_outside_updater_folder(tmp_path):
    archive_path = tmp_path / "updater.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("MotorLocal.exe", b"not updater")
    with pytest.raises(RuntimeError, match="fuera de Actualizador"):
        extract_updater_package(archive_path, tmp_path / "stage" / "Actualizador")


def test_extract_updater_package_requires_internal_runtime(tmp_path):
    archive_path = tmp_path / "updater.zip"
    with zipfile.ZipFile(archive_path, "w") as archive:
        archive.writestr("Actualizador/MotorLocal-Actualizador.exe", b"exe")
    with pytest.raises(RuntimeError, match="_internal"):
        extract_updater_package(archive_path, tmp_path / "stage" / "Actualizador")


def test_unknown_update_mode_is_rejected():
    from updater.actualizador import select_files_for_mode

    with pytest.raises(RuntimeError, match="no válido"):
        select_files_for_mode({}, "everything")



def test_preserve_latest_zip_keeps_only_one_verified_motorlocal_copy(tmp_path):
    import json
    from updater.actualizador import preserve_latest_zip

    app_dir = tmp_path / "Instalacion"
    (app_dir / "Datos" / "Actualizador" / "CopiasZIP").mkdir(parents=True)
    backup = app_dir / "Datos" / "Actualizador" / "CopiasZIP"
    (backup / "MotorLocal-Actualizacion-20261201.zip").write_bytes(b"old1")
    (backup / "MotorLocal-Actualizacion-20261202.zip").write_bytes(b"old2")
    source = tmp_path / "MotorLocal-Windows.zip"
    source.write_bytes(b"verified-current")
    package = {
        "commit": "abc123",
        "version": "0.1.0",
        "package": {
            "sha256": sha(b"verified-current"),
            "size": len(b"verified-current"),
        },
    }

    saved = preserve_latest_zip(source, app_dir, package)

    assert saved.name == "MotorLocal-Windows-ultimo.zip"
    assert saved.read_bytes() == b"verified-current"
    assert sorted(p.name for p in backup.glob("MotorLocal-Windows-*.zip")) == [
        "MotorLocal-Windows-ultimo.zip"
    ]
    metadata = json.loads((backup / "informacion.json").read_text(encoding="utf-8"))
    assert metadata["commit"] == "abc123"
    assert metadata["sha256"] == sha(b"verified-current")



def test_cleanup_legacy_backups_preserves_configuration_and_latest_zip(tmp_path):
    from updater.actualizador import cleanup_legacy_backups

    state = tmp_path / "Datos" / "Actualizador"
    for name in ("respaldo-anterior", "respaldo-en-curso", "respaldo-anterior-temporal"):
        folder = state / name
        folder.mkdir(parents=True)
        (folder / "old.dll").write_bytes(b"old")
    (state / "config.json").parent.mkdir(parents=True, exist_ok=True)
    (state / "config.json").write_text("{}", encoding="utf-8")
    (state / "CopiasZIP").mkdir()
    (state / "CopiasZIP" / "MotorLocal-Windows-ultimo.zip").write_bytes(b"latest")

    cleanup_legacy_backups(state)

    assert not any((state / name).exists() for name in (
        "respaldo-anterior", "respaldo-en-curso", "respaldo-anterior-temporal"
    ))
    assert (state / "config.json").is_file()
    assert (state / "CopiasZIP" / "MotorLocal-Windows-ultimo.zip").read_bytes() == b"latest"


def test_close_motor_gracefully_requests_normal_close_without_force(tmp_path, monkeypatch):
    import updater.actualizador as updater

    calls = []
    scans = {"count": 0}

    class Process:
        info = {"pid": 4321, "name": "MotorLocal.exe"}

    def process_iter(_attrs):
        scans["count"] += 1
        return [Process()] if scans["count"] == 1 else []

    monkeypatch.setattr(updater.psutil, "process_iter", process_iter)
    monkeypatch.setattr(
        updater.subprocess, "run",
        lambda args, **kwargs: calls.append((args, kwargs))
    )
    monkeypatch.setattr(updater.time, "sleep", lambda _seconds: None)

    updater.close_motor_gracefully(timeout=1)

    assert calls
    assert calls[0][0][:3] == ["taskkill", "/PID", "4321"]
    assert "/F" not in calls[0][0]


def test_close_motor_gracefully_aborts_if_application_stays_open(monkeypatch):
    import updater.actualizador as updater

    class Process:
        info = {"pid": 4321, "name": "MotorLocal.exe"}

    monkeypatch.setattr(updater.psutil, "process_iter", lambda _attrs: [Process()])
    monkeypatch.setattr(updater.subprocess, "run", lambda *args, **kwargs: None)
    monkeypatch.setattr(updater.time, "sleep", lambda _seconds: None)

    with pytest.raises(RuntimeError, match="sigue abierto"):
        updater.close_motor_gracefully(timeout=0)
