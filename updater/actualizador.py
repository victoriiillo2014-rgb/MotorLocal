from __future__ import annotations

import hashlib, json, os, shutil, subprocess, sys, tempfile, threading, time, urllib.request, zipfile
from pathlib import Path, PurePosixPath
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

REPO = "victoriiillo2014-rgb/MotorLocal"
# El manifiesto y el ZIP se obtienen de la misma publicación distribution.
MANIFEST_URL = f"https://raw.githubusercontent.com/{REPO}/distribution/manifest.json"
APP_NAME = "MotorLocal.exe"
UPDATER_REL = "Actualizador/MotorLocal-Actualizador.exe"
UPDATER_BUILD = "__BUILD_COMMIT__"
PRESERVE_ROOTS = {"datos", "data", "basedatos", "bibliotecavisual", "copiasseguridad", "configuracion", "logs", "backups"}
PRESERVE_FILES = {"motor_central.db", "pelo.db"}
SKIP_SEARCH = {".git", "cambiador", "datos", "bibliotecavisual", "copiasseguridad", "__pycache__"}
DEFAULT_STATE_DIR = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent / "Datos" / "Actualizador"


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


def preserve_latest_zip(zip_path, state_dir, manifest):
    """Keep the most recently verified distribution ZIP as a recoverable backup."""
    backup_dir = Path(state_dir) / "CopiasZIP"
    backup_dir.mkdir(parents=True, exist_ok=True)
    destination = backup_dir / "MotorLocal-Windows-ultimo.zip"
    temporary = backup_dir / "MotorLocal-Windows-ultimo.zip.tmp"
    shutil.copy2(zip_path, temporary)
    os.replace(temporary, destination)
    metadata = {
        "commit": manifest.get("commit"),
        "version": manifest.get("version"),
        "sha256": manifest["package"]["sha256"],
        "size": manifest["package"]["size"],
        "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    metadata_tmp = backup_dir / "informacion.json.tmp"
    metadata_tmp.write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(metadata_tmp, backup_dir / "informacion.json")
    return destination


def prepare_rolling_backup(state_dir):
    """Create a fresh transaction backup without touching the last successful backup."""
    work = Path(state_dir) / "respaldo-en-curso"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True, exist_ok=True)
    return work


def publish_rolling_backup(work, state_dir):
    """Promote the completed transaction backup, retaining only the previous successful copy."""
    work = Path(work)
    current = Path(state_dir) / "respaldo-anterior"
    previous = Path(state_dir) / "respaldo-anterior-temporal"
    if previous.exists():
        shutil.rmtree(previous)
    moved_current = False
    if current.exists():
        os.replace(current, previous)
        moved_current = True
    try:
        os.replace(work, current)
    except Exception:
        if moved_current and previous.exists() and not current.exists():
            os.replace(previous, current)
        raise
    if previous.exists():
        shutil.rmtree(previous)
    return current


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
    if mode == "motor":
        return {name: item for name, item in files.items() if name != UPDATER_REL}
    if mode == "updater":
        if UPDATER_REL not in files:
            raise RuntimeError("El ZIP no contiene el actualizador.")
        return {UPDATER_REL: files[UPDATER_REL]}
    raise RuntimeError("Tipo de actualización no válido.")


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
        detail = ("Se actualizará únicamente MotorLocal. El actualizador que estás usando permanecerá intacto."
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

    def handoff_updater_replacement(self, staged_exe, root_folder, resume_mode="motor"):
        """Replace the running one-file updater through a hidden PowerShell handoff.

        The helper waits for this process to exit, swaps only the updater EXE,
        starts the replacement, and restores the previous EXE if startup fails.
        MotorLocal's shared _internal directory and all user data stay untouched.
        """
        import base64

        current = Path(sys.executable).resolve()
        replacement = current.with_name(current.stem + ".nuevo.exe")
        backup = current.with_name(current.stem + ".anterior.exe")
        helper_path = None
        try:
            # Remove leftovers from an interrupted previous attempt; never keep
            # a growing collection of updater versions beside the real EXE.
            replacement.unlink(missing_ok=True)
            shutil.copy2(staged_exe, replacement)
            if digest(replacement) != digest(staged_exe):
                raise RuntimeError("La copia temporal del actualizador no supera la verificación SHA-256.")

            def encoded(value):
                return base64.b64encode(str(value).encode("utf-8")).decode("ascii")

            resume_flag = "--resume-updater" if resume_mode == "updater" else "--resume-update"
            values = {
                "TARGET_B64": encoded(current),
                "SOURCE_B64": encoded(replacement),
                "BACKUP_B64": encoded(backup),
                "ROOT_B64": encoded(Path(root_folder).resolve()),
                "PID_VALUE": str(os.getpid()),
                "RESUME_FLAG": resume_flag,
            }
            script = r"""
$ErrorActionPreference = 'Stop'
function Decode-Path([string]$value) {
    return [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($value))
}
$target = Decode-Path 'TARGET_B64'
$source = Decode-Path 'SOURCE_B64'
$backup = Decode-Path 'BACKUP_B64'
$root = Decode-Path 'ROOT_B64'
$pidToWait = [int]PID_VALUE
$resumeFlag = 'RESUME_FLAG'
$newProcess = $null
while (Get-Process -Id $pidToWait -ErrorAction SilentlyContinue) {
    Start-Sleep -Milliseconds 400
}
try {
    if (Test-Path -LiteralPath $backup) {
        Remove-Item -LiteralPath $backup -Force
    }
    Move-Item -LiteralPath $target -Destination $backup
    Move-Item -LiteralPath $source -Destination $target
    $argumentLine = $resumeFlag + ' --root "' + $root + '"'
    $newProcess = Start-Process -FilePath $target -ArgumentList $argumentLine -PassThru
    Start-Sleep -Seconds 4
    if (-not $newProcess -or $newProcess.HasExited) {
        throw 'La nueva versión del actualizador no ha conseguido arrancar.'
    }
    Remove-Item -LiteralPath $backup -Force
} catch {
    if ($newProcess -and -not $newProcess.HasExited) {
        Stop-Process -Id $newProcess.Id -Force -ErrorAction SilentlyContinue
    }
    # Only remove the target when the old executable was safely moved aside.
    # If the first rename failed, leave the original executable untouched.
    if (Test-Path -LiteralPath $backup) {
        if (Test-Path -LiteralPath $target) {
            Remove-Item -LiteralPath $target -Force
        }
        Move-Item -LiteralPath $backup -Destination $target
        try {
            $argumentLine = $resumeFlag + ' --root "' + $root + '"'
            Start-Process -FilePath $target -ArgumentList $argumentLine
        } catch {}
    }
    try {
        Add-Type -AssemblyName System.Windows.Forms
        [System.Windows.Forms.MessageBox]::Show(
            ('No se pudo renovar el actualizador. Se ha intentado restaurar la versión anterior.' + [Environment]::NewLine + $_.Exception.Message),
            'MotorLocal · Actualizador',
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::Error
        ) | Out-Null
    } catch {}
} finally {
    if (Test-Path -LiteralPath $source) {
        Remove-Item -LiteralPath $source -Force -ErrorAction SilentlyContinue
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
                [
                    "powershell.exe", "-NoProfile", "-NonInteractive",
                    "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
                    "-File", str(helper_path),
                ],
                cwd=str(current.parent),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
                creationflags=flags,
            )
            self.root.after(300, self.root.destroy)
        except Exception:
            replacement.unlink(missing_ok=True)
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
        backup = state_dir / "respaldo-anterior"
        backup_work = None
        applied, removed = [], []
        old_manifest_exists = installed_manifest.is_file()
        try:
            self.ui(3, "Consultando la versión publicada…")
            req = urllib.request.Request(MANIFEST_URL, headers={"User-Agent": "MotorLocal-Updater", "Cache-Control": "no-cache, no-store"})
            with urllib.request.urlopen(req, timeout=40) as response:
                manifest = json.loads(response.read().decode("utf-8-sig"))
            package, files = validate_manifest(manifest)
            zip_path = stage_root / "MotorLocal-Windows.zip"
            self.ui(10, "Descargando paquete ZIP completo…")
            download_verified(package["url"], zip_path, package["sha256"].lower(), package["size"], "paquete ZIP")
            stage = stage_root / "contenido"; stage.mkdir()
            self.ui(25, "Paquete verificado. Comprobando todos sus archivos…")
            extract_verified_package(zip_path, stage, files)
            updater_item = files.get(UPDATER_REL)
            if mode == "updater":
                if not getattr(sys, "frozen", False):
                    raise RuntimeError("Para sustituir el actualizador debes ejecutar su archivo EXE.")
                if not updater_item:
                    raise RuntimeError("El ZIP no contiene el actualizador.")
                staged_updater = stage / updater_item[0]
                current_updater = Path(sys.executable).resolve()
                if digest(staged_updater) == digest(current_updater):
                    self.ui(100, "El actualizador ya está en su última versión.")
                    self.root.after(0, lambda: messagebox.showinfo("Actualizador al día", "El actualizador ya está actualizado. MotorLocal no se ha modificado."))
                    return
                self.ui(70, "Preparando la sustitución exclusiva del actualizador…")
                self.handoff_updater_replacement(staged_updater, self.root_folder.get(), resume_mode="updater")
                return
            selected_files = select_files_for_mode(files, mode)
            state_dir.mkdir(parents=True, exist_ok=True)
            zip_backup = preserve_latest_zip(zip_path, state_dir, manifest)
            previous = {}
            try:
                previous = json.loads(installed_manifest.read_text(encoding="utf-8")).get("files", {})
            except Exception:
                pass
            changed = [name for name, (rel, sha, size) in selected_files.items() if not (target / rel).is_file() or digest(target / rel) != sha]
            for name, old_sha in previous.items():
                if name not in files:
                    rel = safe_path(name); local = target / rel
                    if local.is_file() and digest(local) == old_sha:
                        removed.append((name, local))
            if not changed and not removed:
                self.ui(100, "MotorLocal ya está actualizado.")
                self.root.after(0, lambda: messagebox.showinfo("MotorLocal actualizado", f"No hay archivos nuevos ni modificados.\n\nÚltimo ZIP verificado guardado en:\n{zip_backup}"))
                return
            state_dir.mkdir(parents=True, exist_ok=True)
            backup_work = prepare_rolling_backup(state_dir)
            for name in changed:
                rel = selected_files[name][0]; local = target / rel
                if local.is_file():
                    saved = backup_work / rel; saved.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(local, saved)
            for name, local in removed:
                saved = backup_work / "eliminados" / name; saved.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(local, saved)
            if old_manifest_exists:
                shutil.copy2(installed_manifest, backup_work / "install-manifest.json")
            self.ui(65, "Todos los archivos están verificados. Cerrando MotorLocal…")
            try:
                subprocess.run(["taskkill", "/IM", APP_NAME, "/T", "/F"], capture_output=True, timeout=20)
            except Exception:
                pass
            time.sleep(1)
            total = len(changed) + len(removed)
            for index, name in enumerate(changed, 1):
                rel = selected_files[name][0]; local = target / rel
                local.parent.mkdir(parents=True, exist_ok=True)
                os.replace(stage / rel, local); applied.append(local)
                self.ui(65 + index / max(total, 1) * 32, f"Instalando archivos verificados: {index}/{total}")
            for name, local in removed:
                local.unlink(missing_ok=True)
            record = {"commit": manifest.get("commit"), "version": manifest.get("version"), "files": {name: sha for name, (_, sha, _) in files.items()}}
            temp_manifest = state_dir / "install-manifest.tmp"
            temp_manifest.write_text(json.dumps(record, indent=2), encoding="utf-8")
            os.replace(temp_manifest, installed_manifest)
            backup = publish_rolling_backup(backup_work, state_dir)
            backup_work = None
            self.ui(100, "Actualización completada correctamente.")
            msg = f"Archivos de MotorLocal instalados o actualizados: {len(changed)}\nArchivos antiguos retirados: {len(removed)}\n\nZIP completo guardado:\n{zip_backup}\n\nCopia de seguridad de archivos sustituidos:\n{backup}\n\nEl actualizador, tus fotografías, referencias, bases de datos y el Cambiador permanecen intactos."
            self.root.after(0, lambda: messagebox.showinfo("Actualización terminada", msg))
        except Exception as exc:
            for local in reversed(applied):
                saved = backup_work / local.relative_to(target) if backup_work else backup / local.relative_to(target)
                if saved.is_file():
                    local.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(saved, local)
                else:
                    local.unlink(missing_ok=True)
            for name, local in removed:
                saved = backup_work / "eliminados" / name if backup_work else backup / "eliminados" / name
                if saved.is_file():
                    local.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(saved, local)
            saved_manifest = backup_work / "install-manifest.json" if backup_work else backup / "install-manifest.json"
            if saved_manifest.is_file():
                shutil.copy2(saved_manifest, installed_manifest)
            elif not old_manifest_exists:
                installed_manifest.unlink(missing_ok=True)
            self.ui(0, "La actualización se ha cancelado. Se ha restaurado lo que pudo modificarse.")
            self.root.after(0, lambda error=str(exc): messagebox.showerror("No se pudo actualizar", error + "\n\nNo se instalarán archivos sin verificar."))
        finally:
            if backup_work and backup_work.exists():
                shutil.rmtree(backup_work, ignore_errors=True)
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
