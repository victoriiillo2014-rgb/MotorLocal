import hashlib, json, os, shutil, subprocess, time, urllib.request
from pathlib import Path, PurePosixPath
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import threading, tempfile, sys

REPO = "victoriiillo2014-rgb/MotorLocal"
MANIFEST_URL = f"https://raw.githubusercontent.com/{REPO}/distribution/manifest.json"
APP_NAME = "MotorLocal.exe"
def updater_home():
    here = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
    return here.parent if here.name.casefold() == "actualizador" else here

DEFAULT_STATE_DIR = updater_home() / "Datos" / "Actualizador"
PRESERVE = {"Datos", "data", "datos", "BaseDatos", "BibliotecaVisual", "CopiasSeguridad", "Configuracion", "logs", "backups", "motor_central.db", "pelo.db"}

def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""): h.update(chunk)
    return h.hexdigest()

def safe_path(value):
    p = PurePosixPath(value)
    if p.is_absolute() or not p.parts or any(x in ("", ".", "..") for x in p.parts):
        raise RuntimeError("Ruta no válida en el manifiesto: " + value)
    if any(x in PRESERVE for x in p.parts):
        raise RuntimeError("El manifiesto intenta modificar datos protegidos: " + value)
    return Path(*p.parts)

class Updater:
    def __init__(self, root):
        self.root = root
        root.title("Actualizador de MotorLocal")
        root.geometry("540x235")
        root.resizable(False, False)
        self.exe = tk.StringVar(value=self.load_path())
        ttk.Label(root, text="Ejecutable principal de MotorLocal:").pack(anchor="w", padx=18, pady=(18, 5))
        row = ttk.Frame(root); row.pack(fill="x", padx=18)
        ttk.Entry(row, textvariable=self.exe).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Elegir…", command=self.choose).pack(side="left", padx=(8, 0))
        self.status = tk.StringVar(value="Indica dónde está MotorLocal.exe la primera vez.")
        ttk.Label(root, textvariable=self.status, wraplength=500).pack(anchor="w", padx=18, pady=14)
        self.button = ttk.Button(root, text="Buscar y actualizar", command=self.start); self.button.pack(pady=5)
        ttk.Label(root, text="Solo descarga archivos nuevos o modificados. Tus datos se conservan.").pack(pady=8)

    def load_path(self):
        try: return json.loads((DEFAULT_STATE_DIR / "config.json").read_text(encoding="utf-8")).get("exe_path", "")
        except Exception: return ""

    def choose(self):
        p = filedialog.askopenfilename(title="Selecciona MotorLocal.exe", filetypes=[("MotorLocal", "MotorLocal.exe"), ("Ejecutables", "*.exe")])
        if p:
            self.exe.set(p)
            state_dir = p.parent / "Datos" / "Actualizador"
            state_dir.mkdir(parents=True, exist_ok=True)
            (state_dir / "config.json").write_text(json.dumps({"exe_path": p}, indent=2), encoding="utf-8")

    def start(self):
        p = Path(self.exe.get())
        if not p.is_file() or p.name.lower() != APP_NAME.lower():
            messagebox.showwarning("Ubicación necesaria", "Selecciona el archivo MotorLocal.exe correcto."); return
        if not messagebox.askyesno("Actualizar MotorLocal", "Se compararán los archivos con GitHub y solo se descargarán los nuevos o modificados. MotorLocal se cerrará durante la instalación. ¿Continuar?"): return
        state_dir = p.resolve().parent / "Datos" / "Actualizador"
        state_dir.mkdir(parents=True, exist_ok=True)
        (state_dir / "config.json").write_text(json.dumps({"exe_path": str(p.resolve())}, indent=2), encoding="utf-8")
        self.button.configure(state="disabled")
        threading.Thread(target=self.update, daemon=True).start()

    def status_text(self, value): self.root.after(0, self.status.set, value)

    def update(self):
        target = Path(self.exe.get()).resolve().parent
        state_dir = target / "Datos" / "Actualizador"
        installed_manifest = state_dir / "install-manifest.json"
        try:
            self.status_text("Consultando el manifiesto de GitHub…")
            req = urllib.request.Request(MANIFEST_URL, headers={"User-Agent": "MotorLocal-Updater", "Cache-Control": "no-cache"})
            with urllib.request.urlopen(req, timeout=30) as r: manifest = json.loads(r.read().decode("utf-8-sig"))
            if manifest.get("repository") != REPO or not isinstance(manifest.get("files"), list): raise RuntimeError("Manifiesto de GitHub no válido.")
            remote = {}
            for item in manifest["files"]:
                rel = safe_path(item["path"]); sha = item["sha256"].lower()
                if len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha): raise RuntimeError("Huella SHA-256 no válida.")
                remote[rel.as_posix()] = (rel, sha)
            try: previous = json.loads(installed_manifest.read_text(encoding="utf-8")).get("files", {})
            except Exception: previous = {}
            changed = [(n, p, h) for n, (p, h) in remote.items() if not (target / p).is_file() or digest(target / p) != h]
            removed = []
            for name, old_sha in previous.items():
                if name not in remote:
                    rel = safe_path(name); local = target / rel
                    if local.is_file() and digest(local) == old_sha: removed.append((name, local))
            if not changed and not removed:
                self.status_text("MotorLocal ya está actualizado.")
                self.root.after(0, lambda: messagebox.showinfo("MotorLocal actualizado", "No hay archivos nuevos ni modificados.")); return
            try: subprocess.run(["taskkill", "/IM", APP_NAME, "/T", "/F"], capture_output=True, timeout=20)
            except Exception: pass
            time.sleep(1)
            backup = state_dir / ("respaldo-" + time.strftime("%Y%m%d-%H%M%S")); backup.mkdir(parents=True, exist_ok=True)
            stage = Path(tempfile.mkdtemp(prefix="motorlocal-incremental-"))
            applied = []
            try:
                for i, (name, rel, sha) in enumerate(changed, 1):
                    self.status_text(f"Descargando cambios: {i}/{len(changed)}")
                    url = f"https://raw.githubusercontent.com/{REPO}/distribution/{rel.as_posix()}"
                    req = urllib.request.Request(url, headers={"User-Agent": "MotorLocal-Updater"})
                    tmp = stage / rel; tmp.parent.mkdir(parents=True, exist_ok=True)
                    with urllib.request.urlopen(req, timeout=90) as r, tmp.open("wb") as out: shutil.copyfileobj(r, out)
                    if digest(tmp) != sha: raise RuntimeError("No coincide SHA-256: " + name)
                for name, rel, sha in changed:
                    local = target / rel
                    if local.is_file():
                        saved = backup / rel; saved.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(local, saved)
                for name, local in removed:
                    saved = backup / "eliminados" / name; saved.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(local, saved)
                try:
                    for name, rel, sha in changed:
                        local = target / rel; local.parent.mkdir(parents=True, exist_ok=True)
                        os.replace(stage / rel, local); applied.append(local)
                    for name, local in removed: local.unlink(missing_ok=True)
                    installed_manifest.write_text(json.dumps({"commit": manifest["commit"], "version": manifest.get("version", manifest["commit"][:12]), "files": {n: h for n, (_, h) in remote.items()}}, indent=2), encoding="utf-8")
                except Exception:
                    for local in reversed(applied):
                        saved = backup / local.relative_to(target)
                        if saved.is_file(): shutil.copy2(saved, local)
                        else: local.unlink(missing_ok=True)
                    for name, local in removed:
                        saved = backup / "eliminados" / name
                        if saved.is_file(): local.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(saved, local)
                    raise
            finally: shutil.rmtree(stage, ignore_errors=True)
            msg = f"Archivos descargados o sustituidos: {len(changed)}\nArchivos retirados: {len(removed)}\n\nTus fotografías, referencias y bases de datos no se han modificado.\nCopia de seguridad: {backup}"
            self.root.after(0, lambda: messagebox.showinfo("Actualización terminada", msg))
            self.status_text("Actualización completada.")
        except Exception as exc:
            self.root.after(0, lambda e=str(exc): messagebox.showerror("No se pudo actualizar", e + "\n\nSe ha cancelado la operación."))
            self.status_text("La actualización no se ha completado.")
        finally: self.root.after(0, lambda: self.button.configure(state="normal"))

if __name__ == "__main__":
    root = tk.Tk(); Updater(root); root.mainloop()
