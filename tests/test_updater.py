from pathlib import Path
import hashlib
import zipfile

import pytest

from updater.actualizador import MANIFEST_URL, REPO, extract_verified_package, find_motor_executable, preserve_latest_zip, safe_path, validate_manifest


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


def test_preserve_latest_zip_keeps_verified_package_and_metadata(tmp_path):
    archive = tmp_path / "download.zip"
    archive.write_bytes(b"verified zip content")
    manifest_data = {
        "commit": "commit123", "version": "1.2.3",
        "package": {"sha256": sha(b"verified zip content"), "size": len(b"verified zip content")},
    }
    saved = preserve_latest_zip(archive, tmp_path / "Datos" / "Actualizador", manifest_data)
    assert saved.name == "MotorLocal-Windows-ultimo.zip"
    assert saved.read_bytes() == archive.read_bytes()
    metadata = (saved.parent / "informacion.json").read_text(encoding="utf-8")
    assert "commit123" in metadata
    assert manifest_data["package"]["sha256"] in metadata



def test_rolling_backup_replaces_previous_copy_only_after_success(tmp_path):
    from updater.actualizador import prepare_rolling_backup, publish_rolling_backup

    state = tmp_path / "Datos" / "Actualizador"
    state.mkdir(parents=True)
    previous = state / "respaldo-anterior"
    previous.mkdir()
    (previous / "version.txt").write_text("version anterior", encoding="utf-8")

    work = prepare_rolling_backup(state)
    (work / "MotorLocal.exe").write_text("nueva copia", encoding="utf-8")
    published = publish_rolling_backup(work, state)

    assert published == previous
    assert (previous / "MotorLocal.exe").read_text(encoding="utf-8") == "nueva copia"
    assert not (previous / "version.txt").exists()
    assert not (state / "respaldo-anterior-temporal").exists()
    assert not (state / "respaldo-en-curso").exists()


def test_prepare_rolling_backup_does_not_destroy_last_good_backup(tmp_path):
    from updater.actualizador import prepare_rolling_backup

    state = tmp_path / "Datos" / "Actualizador"
    previous = state / "respaldo-anterior"
    previous.mkdir(parents=True)
    (previous / "version.txt").write_text("conservar", encoding="utf-8")

    work = prepare_rolling_backup(state)
    (work / "MotorLocal.exe").write_text("en curso", encoding="utf-8")

    assert (previous / "version.txt").read_text(encoding="utf-8") == "conservar"
    assert (work / "MotorLocal.exe").exists()


def test_manifest_url_uses_distribution_branch():
    assert MANIFEST_URL == f"https://raw.githubusercontent.com/{REPO}/distribution/manifest.json"


def test_motor_update_excludes_the_updater_executable():
    from updater.actualizador import UPDATER_REL, select_files_for_mode

    files = {
        "MotorLocal.exe": (Path("MotorLocal.exe"), sha(b"motor"), 5),
        UPDATER_REL: (Path(UPDATER_REL), sha(b"updater"), 7),
    }
    selected = select_files_for_mode(files, "motor")
    assert set(selected) == {"MotorLocal.exe"}


def test_updater_only_mode_selects_only_the_updater_executable():
    from updater.actualizador import UPDATER_REL, select_files_for_mode

    files = {
        "MotorLocal.exe": (Path("MotorLocal.exe"), sha(b"motor"), 5),
        UPDATER_REL: (Path(UPDATER_REL), sha(b"updater"), 7),
    }
    selected = select_files_for_mode(files, "updater")
    assert set(selected) == {UPDATER_REL}


def test_updater_only_mode_requires_updater_in_package():
    from updater.actualizador import select_files_for_mode

    with pytest.raises(RuntimeError, match="no contiene el actualizador"):
        select_files_for_mode({"MotorLocal.exe": (Path("MotorLocal.exe"), sha(b"motor"), 5)}, "updater")


def test_unknown_update_mode_is_rejected():
    from updater.actualizador import select_files_for_mode

    with pytest.raises(RuntimeError, match="no válido"):
        select_files_for_mode({}, "everything")
