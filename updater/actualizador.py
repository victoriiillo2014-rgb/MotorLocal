import hashlib, json, os, shutil, subprocess, time
from pathlib import Path, PurePosixPath
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import threading, tempfile, sys, urllib.request
from urllib.parse import quote, urlsplit

REPO = "victoriiillo2014-rgb/MotorLocal"
MANIFEST_URL = f"https://raw.githubusercontent.com/{REPO}/distribution/manifest.json"
APP_NAME = "MotorLocal.exe"


def updater_home():
    here = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
    return here.parent if here.name.casefold() == "actualizador" else here


DEFAULT_STATE_DIR = updater_home() / "Datos" / "Actualizador"
PRESERVE_ROOTS = {"datos", "data", "basedatos", "bibliotecavisual", "copiasseguridad", "configuracion", "logs", "backups"}
PRESERVE_FILES = {"motor_central.db", "pelo.db"}
SKIP_SEARCH = {".git", "cambiador", "datos", "bibliotecavisual", "copiasseguridad", "__pycache__"}


def is_protected_path(value):
    """Protege datos propios de la instalación, no carpetas data de dependencias."""
    if not isinstance(value, str) or not value or chr(0) in value:
        return False
    normalized = value.replace(chr(92), "/")
    parts = PurePosixPath(normalized).parts
    if not parts:
        return False
    # Solo se protegen directorios de datos en la raíz de la distribución.
    if parts[0].casefold() in PRESERVE_ROOTS:
        return True
    # Las bases de datos del motor también quedan protegidas por nombre.
    return any(part.casefold() in PRESERVE_FILES for part in parts)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_path(value):
    # Acepta manifiestos antiguos de Windows y normaliza sus separadores.
    if not isinstance(value, str) or not value or chr(0) in value:
        raise RuntimeError("Ruta no válida en el manifiesto: " + str(value))
    normalized = value.replace(chr(92), "/")
    p = PurePosixPath(normalized)
    if (
        p.is_absolute()
        or not p.parts
        or any(x in ("", ".", "..") for x in p.parts)
        or ":" in p.parts[0]
    ):
        raise RuntimeError("Ruta no válida en el manifiesto: " + value)
    if is_protected_path(value):
        raise RuntimeError("El manifiesto intenta modificar datos protegidos: " + value)
    return Path(*p.parts)


def download_verified(url, destination, expected_sha, expected_size=None, name="archivo"):
    """Descarga con reintentos, rutas codificadas y dos orígenes GitHub.

    Comprueba SHA-256 y tamaño antes de permitir que el archivo llegue a
    la fase de instalación. Si el CDN raw sirve una copia antigua, prueba
    también la URL de descarga directa de github.com.
    """
    parsed = urlsplit(url)
    encoded_path = "/".join(quote(part, safe="") for part in parsed.path.split("/"))
    raw_url = parsed._replace(path=encoded_path).geturl()
    fallback_url = raw_url
    marker = "/raw.githubusercontent.com/"
    if marker in url:
        prefix, remainder = url.split(marker, 1)
        pieces = remainder.split("/", 3)
        if len(pieces) == 4:
            owner, repository, branch, relative_path = pieces
            fallback_path = "/".join(
                quote(part, safe="") for part in relative_path.split("/")
            )
            fallback_url = (
                f"https://github.com/{owner}/{repository}/raw/refs/heads/"
                f"{quote(branch, safe='')}/{fallback_path}"
            )

    sources = list(dict.fromkeys([raw_url, fallback_url]))
    last_hash = "no disponible"
    last_size = None
    last_error = "sin respuesta"
    attempt_number = 0
    for source in sources:
        for _ in range(3):
            attempt_number += 1
            separator = "&" if "?" in source else "?"
            request_url = (
                f"{source}{separator}sha256={expected_sha}&retry={attempt_number}"
            )
            request = urllib.request.Request(
                request_url,
                headers={
                    "User-Agent": "MotorLocal-Updater",
                    "Cache-Control": "no-cache, no-store, max-age=0",
                    "Pragma": "no-cache",
                },
            )
            try:
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.unlink(missing_ok=True)
                with urllib.request.urlopen(request, timeout=90) as response:
                    with destination.open("wb") as out:
                        shutil.copyfileobj(response, out)
                last_size = destination.stat().st_size
                last_hash = digest(destination)
                size_ok = expected_size is None or last_size == expected_size
                if last_hash == expected_sha and size_ok:
                    return
                last_error = "El servidor devolvió un archivo, pero su huella o tamaño no coincide."
            except Exception as exc:
                destination.unlink(missing_ok=True)
                last_error = f"{type(exc).__name__}: {exc}"
            time.sleep(min(attempt_number, 3))

    raise RuntimeError(
        f"No coincide la verificación del archivo: {name}\n"
        f"SHA-256 esperado: {expected_sha}\n"
        f"SHA-256 recibido: {last_hash}\n"
        f"Tamaño esperado: {expected_size if expected_size is not None else 'no indicado'} bytes\n"
        f"Tamaño recibido: {last_size if last_size is not None else 'no disponible'} bytes\n"
        f"Último error: {last_error}\n"
        "Se ha cancelado la actualización sin instalar ese archivo. "
        "Se probaron dos rutas de descarga de GitHub con reintentos."
    )


def find_motor_executable(root):
    """Busca MotorLocal.exe bajo la carpeta elegida, sin entrar en la carpeta Cambiador ni en datos."""
    root = Path(root).resolve()
    preferred = [
        root / APP_NAME,
        root / "Instalacion" / APP_NAME,
        root / "Instalación" / APP_NAME,
        root / "MotorLocal" / APP_NAME,
    ]
    for candidate in preferred:
        if candidate.is_file():
            return candidate.resolve()

    matches = []
    for current, dirs, files in os.walk(root):
        current_path = Path(current)
        try:
            depth = len(current_path.relative_to(root).parts)
        except ValueError:
            dirs[:] = []
            continue
        dirs[:] = [
            name for name in dirs
            if not any(blocked in name.casefold() for blocked in SKIP_SEARCH) and depth < 4
        ]
        if depth <= 4 and any(name.casefold() == APP_NAME.casefold() for name in files):
            for name in files:
                if name.casefold() == APP_NAME.casefold():
                    matches.append((depth, (current_path / name).resolve()))
    if not matches:
        return None
    matches.sort(key=lambda item: (item[0], str(item[1]).casefold()))
    if len(matches) > 1 and matches[0][0] == matches[1][0]:
        raise RuntimeError(
            "He encontrado más de un MotorLocal.exe en esa carpeta. "
            "Deja una sola instalación de MotorLocal dentro de la carpeta elegida."
        )
    return matches[0][1]


class Updater:
    def __init__(self, root):
        self.root = root
        root.title("Actualizador de MotorLocal")
        root.geometry("700x390")
        root.resizable(False, False)

        saved_config = self.load_config()
        saved_exe = saved_config.get("exe_path", "")
        self.root_folder = tk.StringVar(value=saved_config.get("root_folder", ""))
        self.exe = tk.StringVar(value=saved_exe)
        ttk.Label(
            root, text="MotorLocal · Actualizador",
            font=("Segoe UI", 16, "bold")
        ).pack(anchor="w", padx=20, pady=(18, 2))
        ttk.Label(
            root,
            text="Actualiza solo los archivos necesarios y conserva tus datos.",
        ).pack(anchor="w", padx=20, pady=(0, 14))
        ttk.Separator(root).pack(fill="x", padx=20, pady=(0, 14))
        ttk.Label(
            root,
            text="Selecciona la carpeta raíz donde tienes MotorLocal y el Cambiador:"
        ).pack(anchor="w", padx=20, pady=(0, 7))

        row = ttk.Frame(root)
        row.pack(fill="x", padx=20)
        ttk.Entry(row, textvariable=self.root_folder).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Elegir carpeta…", command=self.choose_folder).pack(side="left", padx=(8, 0))

        ttk.Label(root, text="Ejecutable de MotorLocal encontrado:").pack(anchor="w", padx=20, pady=(16, 4))
        ttk.Label(
            root, textvariable=self.exe, wraplength=650,
            foreground="#176b3a"
        ).pack(anchor="w", padx=20)

        self.status = tk.StringVar(
            value="Elige la carpeta raíz. Localizaré MotorLocal.exe automáticamente."
        )
        ttk.Label(root, textvariable=self.status, wraplength=650).pack(anchor="w", padx=20, pady=(14, 8))

        self.progress_value = tk.DoubleVar(value=0)
        self.progress_label = tk.StringVar(value="0 %")
        progress_row = ttk.Frame(root)
        progress_row.pack(fill="x", padx=20, pady=(2, 4))
        self.progressbar = ttk.Progressbar(
            progress_row, variable=self.progress_value, maximum=100,
            mode="determinate", length=620
        )
        self.progressbar.pack(side="left", fill="x", expand=True)
        ttk.Label(progress_row, textvariable=self.progress_label, width=6, anchor="e").pack(side="left", padx=(10, 0))

        self.button = ttk.Button(root, text="Buscar y actualizar", command=self.start)
        self.button.pack(pady=12)
        ttk.Label(
            root,
            text="Solo se actualiza MotorLocal. El Cambiador y tus datos permanecen intactos.",
        ).pack(pady=(0, 10))

    def load_config(self):
        try:
            return json.loads((DEFAULT_STATE_DIR / "config.json").read_text(encoding="utf-8"))
        except Exception:
            return {}

    def save_selection(self, exe_path):
        DEFAULT_STATE_DIR.mkdir(parents=True, exist_ok=True)
        (DEFAULT_STATE_DIR / "config.json").write_text(
            json.dumps({
                "root_folder": self.root_folder.get(),
                "exe_path": str(exe_path.resolve()),
            }, indent=2),
            encoding="utf-8",
        )

    def choose_folder(self):
        folder = filedialog.askdirectory(
            title="Selecciona la carpeta raíz que contiene MotorLocal y el Cambiador",
            mustexist=True,
        )
        if not folder:
            return
        self.root_folder.set(folder)
        try:
            found = find_motor_executable(folder)
        except Exception as exc:
            self.exe.set("")
            self.status.set(str(exc))
            messagebox.showwarning("Hay varias instalaciones", str(exc))
            return
        if found is None:
            self.exe.set("")
            self.status.set("No he encontrado MotorLocal.exe. Comprueba que has elegido la carpeta raíz correcta.")
            messagebox.showwarning(
                "No encuentro MotorLocal",
                "En esa carpeta no aparece MotorLocal.exe. Selecciona la carpeta principal que contiene las aplicaciones.",
            )
            return

        self.exe.set(str(found))
        self.save_selection(found)
        self.status.set("¡Encontrado! Este es el ejecutable de MotorLocal que se actualizará.")
        messagebox.showinfo(
            "MotorLocal localizado",
            f"He encontrado el ejecutable del motor aquí:\n\n{found}\n\n"
            "Este es el archivo que actualizaré. El Cambiador no se modificará.",
        )

    def start(self):
        root_folder = Path(self.root_folder.get()).expanduser()
        if not root_folder.is_dir():
            messagebox.showwarning("Carpeta necesaria", "Selecciona primero la carpeta raíz de las aplicaciones.")
            return
        try:
            found = find_motor_executable(root_folder)
        except Exception as exc:
            messagebox.showwarning("No puedo identificar MotorLocal", str(exc))
            return
        if found is None:
            messagebox.showwarning(
                "Ubicación necesaria",
                "No encuentro MotorLocal.exe dentro de la carpeta seleccionada.",
            )
            return
        self.exe.set(str(found))
        self.save_selection(found)
        if not messagebox.askyesno(
            "Actualizar MotorLocal",
            f"El ejecutable localizado es:\n{found}\n\n"
            "Se compararán los archivos con GitHub y solo se descargarán los nuevos o modificados. "
            "MotorLocal se cerrará durante la instalación. "
            "El Cambiador y tus datos no se modificarán. ¿Continuar?",
        ):
            return
        self.button.configure(state="disabled")
        threading.Thread(target=self.update, daemon=True).start()

    def status_text(self, value):
        self.root.after(0, self.status.set, value)

    def set_progress(self, value, label=None):
        def apply():
            self.progress_value.set(max(0, min(100, value)))
            self.progress_label.set(f"{int(value)} %")
            if label:
                self.status.set(label)
        self.root.after(0, apply)

    def update(self):
        target = Path(self.exe.get()).resolve().parent
        state_dir = target / "Datos" / "Actualizador"
        installed_manifest = state_dir / "install-manifest.json"
        try:
            self.status_text("Consultando el manifiesto de GitHub…")
            req = urllib.request.Request(
                MANIFEST_URL,
                headers={"User-Agent": "MotorLocal-Updater", "Cache-Control": "no-cache"},
            )
            with urllib.request.urlopen(req, timeout=30) as response:
                manifest = json.loads(response.read().decode("utf-8-sig"))
            if manifest.get("repository") != REPO or not isinstance(manifest.get("files"), list):
                raise RuntimeError("Manifiesto de GitHub no válido.")

            remote = {}
            for item in manifest["files"]:
                rel = safe_path(item["path"])
                sha = item["sha256"].lower()
                if len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
                    raise RuntimeError("Huella SHA-256 no válida: " + str(item.get("path")))
                size = item.get("size")
                if size is not None and (not isinstance(size, int) or size < 0):
                    raise RuntimeError("Tamaño no válido en el manifiesto: " + str(item.get("path")))
                remote[rel.as_posix()] = (rel, sha, size)

            try:
                previous = json.loads(installed_manifest.read_text(encoding="utf-8")).get("files", {})
            except Exception:
                previous = {}

            changed = [
                (name, path, sha, size)
                for name, (path, sha, size) in remote.items()
                if not (target / path).is_file() or digest(target / path) != sha
            ]
            removed = []
            for name, old_sha in previous.items():
                if name not in remote:
                    rel = safe_path(name)
                    local = target / rel
                    if local.is_file() and digest(local) == old_sha:
                        removed.append((name, local))

            if not changed and not removed:
                self.set_progress(100, "MotorLocal ya está actualizado.")
                self.root.after(
                    0,
                    lambda: messagebox.showinfo(
                        "MotorLocal actualizado",
                        "No hay archivos nuevos ni modificados.",
                    ),
                )
                return

            backup = state_dir / ("respaldo-" + time.strftime("%Y%m%d-%H%M%S"))
            backup.mkdir(parents=True, exist_ok=True)
            stage = Path(tempfile.mkdtemp(prefix="motorlocal-incremental-"))
            applied = []
            try:
                total_downloads = len(changed)
                for index, (name, rel, sha, size) in enumerate(changed, 1):
                    percent = (index / max(total_downloads, 1)) * 75
                    self.set_progress(
                        percent,
                        f"Descargando y verificando archivos: {index}/{total_downloads}",
                    )
                    url = f"https://raw.githubusercontent.com/{REPO}/distribution/{rel.as_posix()}"
                    tmp = stage / rel
                    tmp.parent.mkdir(parents=True, exist_ok=True)
                    download_verified(url, tmp, sha, size, name)

                for name, rel, sha, size in changed:
                    local = target / rel
                    if local.is_file():
                        saved = backup / rel
                        saved.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(local, saved)
                for name, local in removed:
                    saved = backup / "eliminados" / name
                    saved.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(local, saved)

                try:
                    self.status_text("Cerrando MotorLocal para instalar los archivos verificados…")
                    try:
                        subprocess.run(
                            ["taskkill", "/IM", APP_NAME, "/T", "/F"],
                            capture_output=True, timeout=20,
                        )
                    except Exception:
                        pass
                    time.sleep(1)
                    total_apply = len(changed) + len(removed)
                    for index, (name, rel, sha, size) in enumerate(changed, 1):
                        local = target / rel
                        local.parent.mkdir(parents=True, exist_ok=True)
                        os.replace(stage / rel, local)
                        applied.append(local)
                        percent = 75 + (index / max(total_apply, 1)) * 24
                        self.set_progress(percent, f"Instalando archivos: {index}/{total_apply}")
                    for index, (name, local) in enumerate(removed, len(changed) + 1):
                        local.unlink(missing_ok=True)
                        percent = 75 + (index / max(total_apply, 1)) * 24
                        self.set_progress(percent, f"Retirando archivos antiguos: {index}/{total_apply}")
                    installed_manifest.write_text(
                        json.dumps(
                            {
                                "commit": manifest["commit"],
                                "version": manifest.get("version", manifest["commit"][:12]),
                                "files": {name: sha for name, (_, sha) in remote.items()},
                            },
                            indent=2,
                        ),
                        encoding="utf-8",
                    )
                except Exception:
                    for local in reversed(applied):
                        saved = backup / local.relative_to(target)
                        if saved.is_file():
                            shutil.copy2(saved, local)
                        else:
                            local.unlink(missing_ok=True)
                    for name, local in removed:
                        saved = backup / "eliminados" / name
                        if saved.is_file():
                            local.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copy2(saved, local)
                    raise
            finally:
                shutil.rmtree(stage, ignore_errors=True)

            msg = (
                f"Archivos descargados o sustituidos: {len(changed)}\n"
                f"Archivos retirados: {len(removed)}\n\n"
                "Tus fotografías, referencias y bases de datos no se han modificado.\n"
                "El Cambiador tampoco se ha modificado.\n"
                f"Copia de seguridad: {backup}"
            )
            self.set_progress(100, "Actualización completada correctamente.")
            self.root.after(0, lambda: messagebox.showinfo("Actualización terminada", msg))
        except Exception as exc:
            self.root.after(
                0,
                lambda error=str(exc): messagebox.showerror(
                    "No se pudo actualizar",
                    error + "\n\nSe ha cancelado la operación.",
                ),
            )
            self.status_text("La actualización no se ha completado. No se han instalado archivos sin verificar.")
        finally:
            self.root.after(0, lambda: self.button.configure(state="normal"))


if __name__ == "__main__":
    root = tk.Tk()
    Updater(root)
    root.mainloop()
