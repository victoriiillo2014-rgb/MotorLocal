from __future__ import annotations

import hashlib, json, os, shutil, subprocess, sys, tempfile, threading, time, urllib.request, zipfile
from pathlib import Path, PurePosixPath
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import psutil

REPO = "victoriiillo2014-rgb/MotorLocal"
# El manifiesto y el ZIP se obtienen de la misma publicación distribution.
MANIFEST_URL = f"https://github.com/{REPO}/releases/download/latest/manifest.json"
APP_NAME = "MotorLocal.exe"
UPDATER_DIR = "Actualizador"
UPDATER_PREFIX = "Actualizador/"
UPDATER_REL = "Actualizador/MotorLocal-Actualizador.exe"
UPDATER_BUILD = "__BUILD_COMMIT__"
UPDATER_VERSION = "0.2.0"
UPDATER_EXE = "MotorLocal-Actualizador.exe"
PRESERVE_ROOTS = {"datos", "data", "basedatos", "bibliotecavisual", "copiasseguridad", "configuracion", "logs", "backups"}
PRESERVE_FILES = {"motor_central.db", "pelo.db"}
SKIP_SEARCH = {".git", "cambiador", "datos", "bibliotecavisual", "copiasseguridad", "__pycache__"}
if getattr(sys, "frozen", False):
    _INSTALL_ROOT = Path(sys.executable).resolve().parent.parent
else:
    _INSTALL_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_STATE_DIR = _INSTALL_ROOT / "Datos" / "Actualizador"


def safe_path(value):
    if not isinstance(value, str) or not value or chr(0) in value:
        raise RuntimeError("Ruta no válida en el manifiesto: " + str(value))
    p = PurePosixPath(value.replace(chr(92), "/"))
    if p.is_absolute() or not p.parts or any(x in ("", ".", "..") for x in p.parts) or ":" in p.parts[0]:
        raise RuntimeError("Ruta no válida en el manifiesto: " + value)
    if p.parts[0].casefold() in PRESERVE_ROOTS or any(x.casefold() in PRESERVE_FILES for x in p.parts):
        raise RuntimeError("El manifiesto intenta modificar datos protegidos: " + value)
    return Path(*p.parts)


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def validate_manifest(manifest):
    if manifest.get("repository") != REPO or not isinstance(manifest.get("files"), list):
        raise RuntimeError("Manifiesto de GitHub no válido.")
    package = manifest.get("package")
    if not isinstance(package, dict) or not isinstance(package.get("url"), str) or not package["url"].startswith("https://"):
        raise RuntimeError("El manifiesto no contiene una URL HTTPS válida para el ZIP.")
    sha, size = package.get("sha256"), package.get("size")
    if not isinstance(sha, str) or len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha.lower()):
        raise RuntimeError("SHA-256 del paquete ZIP no válido.")
    if not isinstance(size, int) or size <= 0:
        raise RuntimeError("Tamaño del paquete ZIP no válido.")
    files = {}
    for item in manifest["files"]:
        rel = safe_path(item.get("path"))
        file_sha, file_size = item.get("sha256"), item.get("size")
        if not isinstance(file_sha, str) or len(file_sha) != 64 or any(c not in "0123456789abcdef" for c in file_sha.lower()):
            raise RuntimeError("SHA-256 no válido: " + str(item.get("path")))
        if not isinstance(file_size, int) or file_size < 0:
            raise RuntimeError("Tamaño no válido: " + str(item.get("path")))
        name = rel.as_posix()
        if name in files:
            raise RuntimeError("Ruta duplicada en el manifiesto: " + name)
        files[name] = (rel, file_sha.lower(), file_size)
    if not files:
        raise RuntimeError("El manifiesto no contiene archivos.")
    return package, files


def download_verified(url, destination, expected_sha, expected_size, name):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    last_error = "sin respuesta"
    for attempt in range(1, 4):
        sep = "&" if "?" in url else "?"
        request = urllib.request.Request(
            f"{url}{sep}sha256={expected_sha}&retry={attempt}",
            headers={"User-Agent": "MotorLocal-Updater", "Cache-Control": "no-cache, no-store", "Pragma": "no-cache"},
        )
        try:
            with urllib.request.urlopen(request, timeout=180) as response, destination.open("wb") as out:
                shutil.copyfileobj(response, out)
            actual_size, actual_sha = destination.stat().st_size, digest(destination)
            if actual_sha == expected_sha and actual_size == expected_size:
                return
            last_error = f"SHA esperado: {expected_sha}\nSHA recibido: {actual_sha}\nTamaño esperado: {expected_size}\nTamaño recibido: {actual_size}"
        except Exception as exc:
            last_error = str(exc)
        destination.unlink(missing_ok=True)
        if attempt < 3:
            time.sleep(attempt)
    raise RuntimeError(f"No se pudo verificar {name} tras 3 intentos.\n{last_error}\nNo se ha instalado ningún archivo.")


def select_files_for_mode(files, mode):
    updater_files = {name: item for name, item in files.items() if name.startswith(UPDATER_PREFIX)}
    if mode == "motor":
        return {name: item for name, item in files.items() if not name.startswith(UPDATER_PREFIX)}
    if mode == "updater":
        if UPDATER_REL not in updater_files:
            raise RuntimeError("El ZIP no contiene el actualizador.")
        return updater_files
    raise RuntimeError("Tipo de actualización no válido.")


def extract_updater_package(archive_path, destination):
    """Extract the portable updater folder after rejecting unsafe ZIP entries."""
    destination = Path(destination)
    stage = destination.parent / (destination.name + ".extract")
    shutil.rmtree(stage, ignore_errors=True)
    stage.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(archive_path, "r") as archive:
            found = set()
            for info in archive.infolist():
                if info.is_dir():
                    continue
                rel = safe_path(info.filename).as_posix()
                if not rel.startswith(UPDATER_PREFIX) or rel in found:
                    raise RuntimeError("El ZIP portable contiene rutas duplicadas o fuera de Actualizador/.")
                mode = (info.external_attr >> 16) & 0o170000
                if mode == 0o120000:
                    raise RuntimeError("El ZIP portable contiene un enlace simbólico no permitido.")
                found.add(rel)
                target = stage / Path(*PurePosixPath(rel).parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as source, target.open("wb") as output:
                    shutil.copyfileobj(source, output)
        updater_dir = stage / UPDATER_DIR
        if not (updater_dir / UPDATER_EXE).is_file() or not (updater_dir / "_internal").is_dir():
            raise RuntimeError("El paquete portable no contiene el EXE y la carpeta _internal.")
        shutil.rmtree(destination, ignore_errors=True)
        os.replace(updater_dir, destination)
        return destination
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def extract_verified_package(archive_path, stage, files):
    stage = Path(stage)
    with zipfile.ZipFile(archive_path, "r") as archive:
        actual = set()
        infos = {}
        for info in archive.infolist():
            if info.is_dir():
                continue
            name = safe_path(info.filename).as_posix()
            if name in actual:
                raise RuntimeError("El ZIP contiene una ruta duplicada: " + name)
            # No aceptar enlaces simbólicos ni entradas especiales del ZIP.
            mode = (info.external_attr >> 16) & 0o170000
            if mode == 0o120000:
                raise RuntimeError("El ZIP contiene un enlace simbólico no permitido: " + name)
            actual.add(name)
            infos[name] = info
        expected = set(files)
        if actual != expected:
            raise RuntimeError(f"El ZIP no coincide con el manifiesto. Faltan: {sorted(expected-actual)[:8]}; sobran: {sorted(actual-expected)[:8]}")
        for name, (rel, expected_sha, expected_size) in files.items():
            info = infos[name]
            if info.file_size != expected_size:
                raise RuntimeError(
                    f"El tamaño interno del ZIP no coincide para: {name}\n"
                    f"Tamaño esperado: {expected_size} bytes\n"
                    f"Tamaño indicado por el ZIP: {info.file_size} bytes\n"
                    "El paquete se ha rechazado; no se ha instalado ningún archivo."
                )
            dest = stage / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, dest.open("wb") as output:
                shutil.copyfileobj(source, output)
            received_size = dest.stat().st_size
            received_sha = digest(dest)
            if received_size != expected_size or received_sha != expected_sha:
                raise RuntimeError(
                    f"Falló la verificación del archivo: {name}\n"
                    f"Tamaño esperado: {expected_size} bytes\n"
                    f"Tamaño recibido: {received_size} bytes\n"
                    f"SHA-256 esperado: {expected_sha}\n"
                    f"SHA-256 recibido: {received_sha}\n"
                    "El paquete se ha rechazado; no se ha instalado ningún archivo."
                )


def preserve_latest_zip(zip_path, app_dir, manifest):
    """Conserva una sola copia ZIP verificada, igual que el actualizador del Cambiador."""
    backup_dir = Path(app_dir) / "Datos" / "Actualizador" / "CopiasZIP"
    backup_dir.mkdir(parents=True, exist_ok=True)
    destination = backup_dir / "MotorLocal-Windows-ultimo.zip"
    temporary = backup_dir / "MotorLocal-Windows-ultimo.zip.tmp"
    shutil.copy2(zip_path, temporary)
    os.replace(temporary, destination)
    for old_zip in backup_dir.glob("MotorLocal-Actualizacion-*.zip"):
        if old_zip != destination:
            old_zip.unlink(missing_ok=True)
    package = manifest["package"]
    metadata = {
        "commit": manifest.get("commit"),
        "version": manifest.get("version"),
        "sha256": package["sha256"],
        "size": package["size"],
        "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    metadata_tmp = backup_dir / "informacion.json.tmp"
    metadata_tmp.write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(metadata_tmp, backup_dir / "informacion.json")
    return destination


def cleanup_legacy_backups(state_dir):
    """Retira las copias históricas del actualizador anterior tras una operación segura."""
    state_dir = Path(state_dir)
    for name in ("respaldo-anterior", "respaldo-en-curso", "respaldo-anterior-temporal"):
        path = state_dir / name
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)


def running_motor_pids():
    pids = []
    for process in psutil.process_iter(["pid", "name"]):
        try:
            if (process.info.get("name") or "").casefold() == APP_NAME.casefold():
                pids.append(int(process.info["pid"]))
        except (psutil.NoSuchProcess, psutil.AccessDenied, KeyError, TypeError, ValueError):
            continue
    return pids


def close_motor_gracefully(timeout=15):
    """Solicita el cierre normal de MotorLocal y no fuerza la terminación."""
    pids = running_motor_pids()
    for pid in pids:
        try:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T"],
                capture_output=True, timeout=8
            )
        except (OSError, subprocess.TimeoutExpired):
            pass

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not running_motor_pids():
            return
        time.sleep(0.2)
    if running_motor_pids():
        raise RuntimeError(
            "MotorLocal sigue abierto y no se ha podido cerrar correctamente. "
            "Cierra MotorLocal y vuelve a pulsar «Actualizar». No se ha modificado ningún archivo."
        )


def find_motor_executable(root):
    root = Path(root).resolve()
    for candidate in (root / APP_NAME, root / "Instalacion" / APP_NAME, root / "Instalación" / APP_NAME, root / "MotorLocal" / APP_NAME):
        if candidate.is_file():
            return candidate.resolve()
    matches = []
    for current, dirs, names in os.walk(root):
        current_path = Path(current)
        depth = len(current_path.relative_to(root).parts)
        dirs[:] = [n for n in dirs if not any(x in n.casefold() for x in SKIP_SEARCH) and depth < 4]
        if depth <= 4:
            matches.extend((depth, (current_path / n).resolve()) for n in names if n.casefold() == APP_NAME.casefold())
    if not matches:
        return None
    matches.sort(key=lambda x: (x[0], str(x[1]).casefold()))
    if len(matches) > 1 and matches[0][0] == matches[1][0]:
        raise RuntimeError("He encontrado más de un MotorLocal.exe. Selecciona una carpeta que identifique una sola instalación.")
    return matches[0][1]


class Updater:
    def __init__(self, root, resume_root=None, resume_updater=False):
        self.root = root
        root.title("Actualizador de MotorLocal")
        root.geometry("720x420")
        root.minsize(520, 360)
        root.resizable(True, True)
        config = self.load_config()
        self.root_folder = tk.StringVar(value=str(resume_root) if resume_root else config.get("root_folder", ""))
        self.exe = tk.StringVar(value=config.get("exe_path", ""))
        ttk.Label(root, text="MotorLocal · Actualizador", font=("Segoe UI", 17, "bold")).pack(anchor="w", padx=22, pady=(20, 3))
        ttk.Label(root, text="Paquete completo verificado antes de instalar. Tus datos permanecen intactos.", wraplength=670).pack(anchor="w", padx=22, pady=(0, 16))
        ttk.Separator(root).pack(fill="x", padx=22, pady=(0, 16))
        ttk.Label(root, text="Carpeta raíz donde están MotorLocal y el Cambiador:").pack(anchor="w", padx=22, pady=(0, 7))
        row = ttk.Frame(root); row.pack(fill="x", padx=22)
        ttk.Entry(row, textvariable=self.root_folder).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Elegir carpeta…", command=self.choose_folder).pack(side="left", padx=(8, 0))
        ttk.Label(root, text="Ejecutable de MotorLocal localizado:").pack(anchor="w", padx=22, pady=(17, 4))
        ttk.Label(root, textvariable=self.exe, wraplength=670, foreground="#176b3a").pack(anchor="w", padx=22)
        self.status = tk.StringVar(value="Selecciona la carpeta raíz para localizar MotorLocal.exe.")
        ttk.Label(root, textvariable=self.status, wraplength=670).pack(anchor="w", padx=22, pady=(18, 8))
        self.progress = tk.DoubleVar(value=0)
        ttk.Progressbar(root, variable=self.progress, maximum=100).pack(fill="x", padx=22, pady=(2, 4))
        self.percent = tk.StringVar(value="0 %")
        ttk.Label(root, textvariable=self.percent).pack(anchor="e", padx=22)
        actions = ttk.Frame(root)
        actions.pack(pady=14)
        self.button_motor = ttk.Button(actions, text="Actualizar MotorLocal", command=lambda: self.start("motor"))
        self.button_motor.pack(side="left", padx=6)
        self.button_updater = ttk.Button(actions, text="Actualizar solo el actualizador", command=lambda: self.start("updater"))
        self.button_updater.pack(side="left", padx=6)
        self.action_buttons = (self.button_motor, self.button_updater)
        ttk.Label(root, text="No modifica el Cambiador, fotografías, referencias ni bases de datos.", wraplength=670).pack(pady=(0, 12))
        root.update_idletasks()
        x = (root.winfo_screenwidth() - root.winfo_width()) // 2
        y = (root.winfo_screenheight() - root.winfo_height()) // 2
        root.geometry(f"+{max(0,x)}+{max(0,y)}")
        if resume_root or resume_updater:
            try:
                selected_root = resume_root or self.root_folder.get()
                found = find_motor_executable(selected_root)
                if found:
                    self.root_folder.set(str(Path(selected_root)))
                    self.exe.set(str(found))
                    self.save_selection(found)
                    if resume_updater:
                        self.status.set("Actualizador renovado. MotorLocal no se ha modificado.")
                        self.root.after(700, lambda: messagebox.showinfo("Actualizador actualizado", "El actualizador se ha sustituido correctamente. MotorLocal no se ha modificado."))
                    else:
                        self.status.set("Actualizador renovado. Continuando con la actualización de MotorLocal…")
                        self.root.after(700, lambda: self.start("motor", auto=True))
            except Exception as exc:
                self.root.after(700, lambda error=str(exc): messagebox.showerror("No se pudo continuar", error))

    def load_config(self):
        try:
            return json.loads((DEFAULT_STATE_DIR / "config.json").read_text(encoding="utf-8"))
        except Exception:
            return {}

    def save_selection(self, exe_path):
        DEFAULT_STATE_DIR.mkdir(parents=True, exist_ok=True)
        (DEFAULT_STATE_DIR / "config.json").write_text(json.dumps({"root_folder": self.root_folder.get(), "exe_path": str(exe_path.resolve())}, indent=2), encoding="utf-8")

    def choose_folder(self):
        folder = filedialog.askdirectory(title="Selecciona la carpeta que contiene las aplicaciones", mustexist=True)
        if not folder:
            return
        self.root_folder.set(folder)
        try:
            found = find_motor_executable(folder)
        except Exception as exc:
            messagebox.showwarning("No puedo identificar MotorLocal", str(exc)); return
        if found is None:
            self.exe.set(""); self.status.set("No encuentro MotorLocal.exe en esa carpeta.")
            messagebox.showwarning("MotorLocal no encontrado", "Selecciona la carpeta principal que contiene MotorLocal."); return
        self.exe.set(str(found)); self.save_selection(found); self.status.set("MotorLocal localizado correctamente.")

    def start(self, mode="motor", auto=False):
        folder = Path(self.root_folder.get()).expanduser()
        if not folder.is_dir():
            messagebox.showwarning("Carpeta necesaria", "Selecciona primero la carpeta raíz."); return
        try:
            found = find_motor_executable(folder)
        except Exception as exc:
            messagebox.showwarning("No puedo identificar MotorLocal", str(exc)); return
        if found is None:
            messagebox.showwarning("MotorLocal no encontrado", "No aparece MotorLocal.exe en la carpeta seleccionada."); return
        self.exe.set(str(found)); self.save_selection(found)
        title = "Actualizar MotorLocal" if mode == "motor" else "Actualizar solo el actualizador"
        detail = ("Se actualizará MotorLocal. Si hay una versión nueva del actualizador, se renovará primero y continuará automáticamente. Tus datos permanecerán intactos."
                  if mode == "motor" else
                  "Se sustituirá únicamente el actualizador. MotorLocal, sus archivos y tus datos permanecerán intactos.")
        if not auto and not messagebox.askyesno(title, f"Instalación localizada:\n{found}\n\n{detail}\n\nSe descargará y verificará el paquete oficial antes de realizar cambios.\n\n¿Continuar?"):
            return
        for button in self.action_buttons:
            button.configure(state="disabled")
        threading.Thread(target=self.update, args=(mode,), daemon=True).start()

    def ask_updater_replacement(self):
        event = threading.Event()
        answer = {'yes': False}
        def ask():
            answer['yes'] = messagebox.askyesno(
                'Actualización del actualizador disponible',
                'El ZIP contiene una versión nueva del actualizador. ¿Quieres sustituir la versión actual? Se cerrará y se abrirá la nueva para terminar la actualización de MotorLocal.'
            )
            event.set()
        self.root.after(0, ask)
        event.wait()
        return answer['yes']

    def handoff_updater_replacement(self, staged_dir, root_folder, resume_mode="motor"):
        """Replace the complete portable updater folder like CambiadorChroma."""
        import base64

        current_dir = Path(sys.executable).resolve().parent
        current_exe = current_dir / UPDATER_EXE
        if not current_exe.is_file() or current_dir.name.casefold() != "actualizador":
            raise RuntimeError(
                "No puedo sustituir el actualizador de forma segura. "
                "Debe ejecutarse desde la carpeta Actualizador de MotorLocal."
            )

        # Migración automática desde el actualizador antiguo de un solo EXE.
        # Conserva la ruta guardada y evita pedir al usuario que vuelva a localizar MotorLocal.
        legacy_config = current_dir / "Datos" / "Actualizador" / "config.json"
        app_state_dir = Path(self.exe.get()).resolve().parent / "Datos" / "Actualizador"
        new_config = app_state_dir / "config.json"
        if legacy_config.is_file() and not new_config.exists():
            app_state_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(legacy_config, new_config)
        replacement_dir = current_dir.with_name(current_dir.name + ".new")
        backup_dir = current_dir.with_name(current_dir.name + ".old")
        helper_path = None
        try:
            shutil.rmtree(replacement_dir, ignore_errors=True)
            shutil.copytree(staged_dir, replacement_dir)
            new_exe = replacement_dir / UPDATER_EXE
            if not new_exe.is_file() or not (replacement_dir / "_internal").is_dir():
                raise RuntimeError("La carpeta nueva del actualizador está incompleta.")

            def encoded(value):
                return base64.b64encode(str(value).encode("utf-8")).decode("ascii")

            resume_flag = "--resume-updater" if resume_mode == "updater" else "--resume-update"
            values = {
                "CURRENT_B64": encoded(current_dir),
                "NEW_B64": encoded(replacement_dir),
                "BACKUP_B64": encoded(backup_dir),
                "ROOT_B64": encoded(Path(root_folder).resolve()),
                "PID_VALUE": str(os.getpid()),
                "RESUME_FLAG": resume_flag,
                "UPDATER_EXE": UPDATER_EXE,
            }
            script = r"""
$ErrorActionPreference = 'Stop'
function Decode-Path([string]$value) {
    return [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($value))
}
$currentDir = Decode-Path 'CURRENT_B64'
$newDir = Decode-Path 'NEW_B64'
$backupDir = Decode-Path 'BACKUP_B64'
$root = Decode-Path 'ROOT_B64'
$pidToWait = [int]PID_VALUE
$resumeFlag = 'RESUME_FLAG'
$exeName = 'UPDATER_EXE'
$newProcess = $null
while (Get-Process -Id $pidToWait -ErrorAction SilentlyContinue) {
    Start-Sleep -Milliseconds 400
}
try {
    if (Test-Path -LiteralPath $backupDir) {
        Remove-Item -LiteralPath $backupDir -Recurse -Force
    }
    Move-Item -LiteralPath $currentDir -Destination $backupDir
    Move-Item -LiteralPath $newDir -Destination $currentDir
    $exe = Join-Path $currentDir $exeName
    $argumentLine = $resumeFlag + ' --root "' + $root + '"'
    $newProcess = Start-Process -FilePath $exe -ArgumentList $argumentLine -PassThru
    Start-Sleep -Seconds 4
    if (-not $newProcess -or $newProcess.HasExited) {
        throw 'La nueva versión del actualizador no ha conseguido arrancar.'
    }
    Remove-Item -LiteralPath $backupDir -Recurse -Force
} catch {
    if ($newProcess -and -not $newProcess.HasExited) {
        Stop-Process -Id $newProcess.Id -Force -ErrorAction SilentlyContinue
    }
    if (Test-Path -LiteralPath $backupDir) {
        if (Test-Path -LiteralPath $currentDir) {
            Remove-Item -LiteralPath $currentDir -Recurse -Force
        }
        Move-Item -LiteralPath $backupDir -Destination $currentDir
        try {
            $oldExe = Join-Path $currentDir $exeName
            $argumentLine = $resumeFlag + ' --root "' + $root + '"'
            Start-Process -FilePath $oldExe -ArgumentList $argumentLine
        } catch {}
    }
    try {
        Add-Type -AssemblyName System.Windows.Forms
        [System.Windows.Forms.MessageBox]::Show(
            ('No se pudo renovar el actualizador. Se ha intentado restaurar la carpeta anterior.' + [Environment]::NewLine + $_.Exception.Message),
            'MotorLocal · Actualizador',
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Error
        ) | Out-Null
    } catch {}
} finally {
    if (Test-Path -LiteralPath $newDir) {
        Remove-Item -LiteralPath $newDir -Recurse -Force -ErrorAction SilentlyContinue
    }
    if (Test-Path -LiteralPath $PSCommandPath) {
        Remove-Item -LiteralPath $PSCommandPath -Force -ErrorAction SilentlyContinue
    }
}
"""
            for key, value in values.items():
                script = script.replace(key, value)
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", suffix=".ps1",
                prefix="motorlocal-updater-", delete=False
            ) as helper:
                helper.write(script)
                helper_path = Path(helper.name)
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            subprocess.Popen(
                ["powershell.exe", "-NoProfile", "-NonInteractive",
                 "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
                 "-File", str(helper_path)],
                cwd=str(current_dir.parent),
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, close_fds=True, creationflags=flags,
            )
            self.root.after(300, self.root.destroy)
        except Exception:
            shutil.rmtree(replacement_dir, ignore_errors=True)
            if helper_path is not None:
                helper_path.unlink(missing_ok=True)
            raise

    def ui(self, percent, status):
        def apply():
            self.progress.set(max(0, min(100, percent))); self.percent.set(f"{int(percent)} %"); self.status.set(status)
        self.root.after(0, apply)

    def update(self, mode="motor"):
        target = Path(self.exe.get()).resolve().parent
        state_dir = target / "Datos" / "Actualizador"
        installed_manifest = state_dir / "install-manifest.json"
        stage_root = Path(tempfile.mkdtemp(prefix="motorlocal-update-"))
        backup_work = stage_root / "respaldo-en-curso"
        applied, removed = [], []
        old_manifest = installed_manifest.read_bytes() if installed_manifest.is_file() else None
        try:
            self.ui(3, "Consultando la versión publicada…")
            req = urllib.request.Request(
                MANIFEST_URL,
                headers={"User-Agent": "MotorLocal-Updater",
                         "Cache-Control": "no-cache, no-store", "Pragma": "no-cache"},
            )
            with urllib.request.urlopen(req, timeout=40) as response:
                manifest = json.loads(response.read().decode("utf-8-sig"))
            package, files = validate_manifest(manifest)

            if mode not in {"motor", "updater"}:
                raise RuntimeError("Tipo de actualización no válido.")

            # Igual que CambiadorChroma: comprobar y renovar primero el actualizador.
            updater_meta = manifest.get("updater")
            if not isinstance(updater_meta, dict):
                raise RuntimeError("El manifiesto no contiene el paquete portable del actualizador.")
            updater_url = updater_meta.get("url")
            updater_sha = updater_meta.get("sha256")
            updater_size = updater_meta.get("size")
            updater_commit = updater_meta.get("commit")
            if (not isinstance(updater_url, str) or not updater_url.startswith("https://")
                    or not isinstance(updater_sha, str) or len(updater_sha) != 64
                    or any(char not in "0123456789abcdefABCDEF" for char in updater_sha)
                    or not isinstance(updater_size, int) or updater_size <= 0
                    or not isinstance(updater_commit, str) or not updater_commit):
                raise RuntimeError("Los datos del paquete portable del actualizador no son válidos.")

            updater_is_new = updater_commit != UPDATER_BUILD
            if mode == "updater" and not updater_is_new:
                self.ui(100, "El actualizador ya está en su última versión.")
                self.root.after(0, lambda: messagebox.showinfo(
                    "Actualizador al día",
                    "El actualizador ya está actualizado. MotorLocal no se ha modificado.",
                ))
                return

            if updater_is_new:
                updater_zip = stage_root / "MotorLocal-Actualizador-portable.zip"
                self.ui(15, "Descargando el paquete portable del actualizador…")
                download_verified(updater_url, updater_zip, updater_sha.lower(),
                                  updater_size, "paquete portable del actualizador")
                extracted = stage_root / "extraido"
                extracted.mkdir()
                staged_dir = extract_updater_package(updater_zip, extracted / UPDATER_DIR)
                self.ui(80, "Preparando la sustitución completa de la carpeta del actualizador…")
                self.handoff_updater_replacement(
                    staged_dir, self.root_folder.get(), resume_mode=mode
                )
                return

            if mode == "updater":
                self.ui(100, "El actualizador ya está en su última versión.")
                return

            if mode != "motor":
                raise RuntimeError("Tipo de actualización no válido.")
            zip_path = stage_root / "MotorLocal-Windows.zip"
            self.ui(10, "Descargando paquete ZIP de MotorLocal…")
            download_verified(package["url"], zip_path, package["sha256"].lower(),
                              package["size"], "paquete ZIP")
            stage = stage_root / "contenido"
            stage.mkdir()
            self.ui(25, "Paquete verificado. Comprobando todos sus archivos…")
            extract_verified_package(zip_path, stage, files)
            # Igual que Cambiador: mantener solo el último ZIP verificado, no una copia por versión.
            preserve_latest_zip(zip_path, target, manifest)
            selected_files = select_files_for_mode(files, "motor")
            state_dir.mkdir(parents=True, exist_ok=True)
            previous = {}
            try:
                previous = json.loads(installed_manifest.read_text(encoding="utf-8")).get("files", {})
            except Exception:
                pass
            changed = [
                name for name, (rel, sha, size) in selected_files.items()
                if not (target / rel).is_file() or digest(target / rel) != sha
            ]
            for name, old_sha in previous.items():
                if name not in files:
                    rel = safe_path(name)
                    local = target / rel
                    if local.is_file() and digest(local) == old_sha:
                        removed.append((name, local))
            if not changed and not removed:
                cleanup_legacy_backups(state_dir)
                self.ui(100, "MotorLocal ya está actualizado.")
                self.root.after(0, lambda: messagebox.showinfo(
                    "MotorLocal actualizado",
                    "No hay archivos nuevos ni modificados. No se han creado copias adicionales.",
                ))
                return

            backup_work.mkdir(parents=True, exist_ok=True)
            for name in changed:
                rel = selected_files[name][0]
                local = target / rel
                if local.is_file():
                    saved = backup_work / rel
                    saved.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(local, saved)
            for name, local in removed:
                saved = backup_work / "eliminados" / name
                saved.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(local, saved)
            if old_manifest is not None:
                (backup_work / "install-manifest.json").write_bytes(old_manifest)

            self.ui(65, "Todos los archivos están verificados. Cerrando MotorLocal…")
            close_motor_gracefully()
            total = len(changed) + len(removed)
            for index, name in enumerate(changed, 1):
                rel = selected_files[name][0]
                local = target / rel
                local.parent.mkdir(parents=True, exist_ok=True)
                os.replace(stage / rel, local)
                applied.append(local)
                self.ui(65 + index / max(total, 1) * 32,
                        f"Instalando archivos verificados: {index}/{total}")
            for name, local in removed:
                local.unlink(missing_ok=True)

            record = {
                "commit": manifest.get("commit"),
                "version": manifest.get("version"),
                "files": {name: sha for name, (_, sha, _) in files.items()},
            }
            temp_manifest = state_dir / "install-manifest.tmp"
            temp_manifest.write_text(json.dumps(record, indent=2), encoding="utf-8")
            os.replace(temp_manifest, installed_manifest)
            cleanup_legacy_backups(state_dir)
            self.ui(100, "Actualización completada correctamente.")
            msg = (
                f"Archivos de MotorLocal instalados o actualizados: {len(changed)}\n"
                f"Archivos antiguos retirados: {len(removed)}\n\n"
                "La actualización se ha completado. Los archivos temporales y la copia "
                "de seguridad de esta operación se eliminarán automáticamente.\n\n"
                "El actualizador, tus fotografías, referencias, bases de datos y el Cambiador "
                "permanecen intactos."
            )
            self.root.after(0, lambda: messagebox.showinfo("Actualización terminada", msg))
        except Exception as exc:
            for local in reversed(applied):
                saved = backup_work / local.relative_to(target)
                if saved.is_file():
                    local.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(saved, local)
                else:
                    local.unlink(missing_ok=True)
            for name, local in removed:
                saved = backup_work / "eliminados" / name
                if saved.is_file():
                    local.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(saved, local)
            saved_manifest = backup_work / "install-manifest.json"
            if saved_manifest.is_file():
                state_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(saved_manifest, installed_manifest)
            elif old_manifest is None:
                installed_manifest.unlink(missing_ok=True)
            self.ui(0, "La actualización se ha cancelado. Se ha restaurado lo que pudo modificarse.")
            self.root.after(0, lambda error=str(exc): messagebox.showerror(
                "No se pudo actualizar",
                error + "\n\nNo se instalarán archivos sin verificar.",
            ))
        finally:
            shutil.rmtree(stage_root, ignore_errors=True)
            self.root.after(0, lambda: [button.configure(state="normal") for button in self.action_buttons])


if __name__ == "__main__":
    resume_root = None
    resume_updater = "--resume-updater" in sys.argv
    if "--resume-update" in sys.argv or resume_updater:
        try:
            resume_index = sys.argv.index("--root")
            resume_root = sys.argv[resume_index + 1]
        except (ValueError, IndexError):
            raise SystemExit("Falta la carpeta raíz para continuar la actualización.")
    root = tk.Tk()
    Updater(root, resume_root=resume_root, resume_updater=resume_updater)
    root.mainloop()

# Asegura recompilar el actualizador portable con el endpoint de manifiesto de GitHub Release.
