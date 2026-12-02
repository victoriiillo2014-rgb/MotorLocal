from pathlib import Path
import hashlib
import io

import pytest

from updater.actualizador import download_verified, find_motor_executable, safe_path


def test_safe_path_normalizes_windows_manifest_separators():
    assert safe_path("_internal" + chr(92) + "python311.dll") == Path("_internal/python311.dll")


@pytest.mark.parametrize(
    "value",
    [
        "../outside.txt",
        ".." + chr(92) + "outside.txt",
        "/absolute/file",
        "C:" + chr(92) + "Windows" + chr(92) + "system.ini",
        "Datos/motor_central.db",
        "datos/pelo.db",
        "BibliotecaVisual/foto.png",
    ],
)
def test_safe_path_rejects_traversal_absolute_and_user_data(value):
    with pytest.raises(RuntimeError):
        safe_path(value)


def test_find_motor_executable_ignores_cambiador_and_data(tmp_path):
    root = tmp_path
    ignored = root / "Cambiador" / "MotorLocal.exe"
    ignored.parent.mkdir()
    ignored.write_bytes(b"not the motor")
    ignored_data = root / "Datos" / "MotorLocal.exe"
    ignored_data.parent.mkdir()
    ignored_data.write_bytes(b"not the motor")
    real = root / "Instalacion" / "MotorLocal.exe"
    real.parent.mkdir()
    real.write_bytes(b"motor")

    assert find_motor_executable(root) == real.resolve()


def test_find_motor_executable_reports_ambiguous_installations(tmp_path):
    first = tmp_path / "A" / "MotorLocal.exe"
    second = tmp_path / "B" / "MotorLocal.exe"
    first.parent.mkdir()
    second.parent.mkdir()
    first.write_bytes(b"a")
    second.write_bytes(b"b")

    with pytest.raises(RuntimeError, match="más de un MotorLocal.exe"):
        find_motor_executable(tmp_path)

@pytest.mark.parametrize(
    "value",
    [
        "_internal/numpy/lib/tests/data/sample.npy",
        "_internal/numpy/random/tests/data/sample.csv",
        "_internal/numpy.libs/libopenblas.dll",
    ],
)
def test_safe_path_allows_numpy_dependency_paths(value):
    assert safe_path(value) == Path(value)


def test_safe_path_still_protects_root_data_directory():
    with pytest.raises(RuntimeError, match="datos protegidos"):
        safe_path("data/user-file.db")



def test_download_verified_falls_back_to_github_download_url(tmp_path, monkeypatch):
    import updater.actualizador as updater

    payload = b"contenido correcto"
    expected = hashlib.sha256(payload).hexdigest()
    requests = []

    def fake_urlopen(request, timeout=90):
        requests.append(request.full_url)
        if "raw.githubusercontent.com" in request.full_url:
            return io.BytesIO(b"respuesta antigua de CDN")
        return io.BytesIO(payload)

    monkeypatch.setattr(updater.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(updater.time, "sleep", lambda _seconds: None)
    destination = tmp_path / "stage" / "archivo.bin"

    download_verified(
        "https://raw.githubusercontent.com/owner/repo/distribution/carpeta/archivo.bin",
        destination,
        expected,
        len(payload),
        "carpeta/archivo.bin",
    )

    assert destination.read_bytes() == payload
    assert len(requests) >= 2
    assert any("github.com/owner/repo/raw/refs/heads/distribution/" in url for url in requests)


def test_download_verified_rejects_mismatched_content(tmp_path, monkeypatch):
    import updater.actualizador as updater

    monkeypatch.setattr(
        updater.urllib.request,
        "urlopen",
        lambda request, timeout=90: io.BytesIO(b"contenido incorrecto"),
    )
    monkeypatch.setattr(updater.time, "sleep", lambda _seconds: None)
    destination = tmp_path / "archivo.bin"
    expected = hashlib.sha256(b"contenido correcto").hexdigest()

    with pytest.raises(RuntimeError, match="No coincide la verificación"):
        download_verified(
            "https://raw.githubusercontent.com/owner/repo/distribution/archivo.bin",
            destination,
            expected,
            len(b"contenido correcto"),
            "archivo.bin",
        )

    assert not destination.exists()
