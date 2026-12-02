import json
import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

REPO_API = "https://api.github.com/repos/victoriiillo2014-rgb/MotorLocal/releases/latest"
ASSET_NAME = "MotorLocal-Windows.zip"
APP_NAME = "MotorLocal.exe"
STATE_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "MotorLocal" / "Actualizador"
STATE_FILE = STATE_DIR / "config.json"
PRESERVE_NAMES = {"Datos", "data", "datos", "BaseDatos", "BibliotecaVisual", "CopiasSeguridad", "Configuracion", "logs", "backups", "motor_central.db", "pelo.db"}

class Updater:
    def __init__(self, root):
        self.root = root
        root.title("Actualizador de MotorLocal")
        root.geometry("520x220")
        root.resizable(False, False)
        self.exe_path = tk.StringVar(value=self.load_path())
        ttk.Label(root, text="Ejecutable principal de MotorLocal:").pack(anchor="w", padx=18, pady=(18, 5))
        row = ttk.Frame(root); row.pack(fill="x", padx=18)
        ttk.Entry(row, textvariable=self.exe_path).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Elegir…", command=self.choose).pack(side="left", padx=(8, 0))
        self.status = tk.StringVar(value="Indica dónde está MotorLocal.exe la primera vez.")
        ttk.Label(root, textvariable=self.status, wraplength=480).pack(anchor="w", padx=18, pady=14)
        self.button = ttk.Button(root, text="Buscar y actualizar", command=self.start)
        self.button.pack(pady=5)
        ttk.Label(root, text="Tus fotografías, referencias y bases de datos se conservan.").pack(pady=8)

    def load_path(self):
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8")).get("exe_path", "")
        except Exception:
            return ""

    def choose(self):
        p = filedialog.askopenfilename(title="Selecciona MotorLocal.exe", filetypes=[("MotorLocal", "MotorLocal.exe"), ("Ejecutables", "*.exe")])
        if p:
            self.exe_path.set(p)
            self.save_path()

    def save_path(self):
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps({"exe_path": self.exe_path.get()}, indent=2), encoding="utf-8")

    def start(self):
        p = Path(self.exe_path.get())
        if not p.is_file() or p.name.lower() != APP_NAME.lower():
            messagebox.showwarning("Ubicación necesaria", "Selecciona el archivo MotorLocal.exe correcto.")
            return
        self.save_path()
        # Solicita elevación UAC si la instalación está protegida (por ejemplo, Program Files).
        try:
            if not ctypes.windll.shell32.IsUserAnAdmin():
                result = ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, "", None, 1)
                if result > 32:
                    self.root.destroy()
                    return
                raise RuntimeError("No se pudieron conceder permisos para actualizar la carpeta elegida.")
        except AttributeError:
            pass
        self.button.configure(state="disabled")
        threading.Thread(target=self.update, daemon=True).start()

    def set_status(self, value):
        self.root.after(0, self.status.set, value)

    def update(self):
        try:
            self.set_status("Consultando la última versión de GitHub…")
            req = urllib.request.Request(REPO_API, headers={"User-Agent": "MotorLocal-Updater"})
            with urllib.request.urlopen(req, timeout=30) as response:
                release = json.loads(response.read().decode("utf-8"))
            asset = next((a for a in release.get("assets", []) if a.get("name") == ASSET_NAME), None)
            if not asset:
                raise RuntimeError("La Release más reciente todavía no contiene el ZIP de MotorLocal.")
            installed = Path(self.exe_path.get()).resolve()
            target = installed.parent
            STATE_DIR.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix="motorlocal-update-") as tmp:
                tmp = Path(tmp)
                archive = tmp / ASSET_NAME
                self.set_status("Descargando la actualización…")
                req = urllib.request.Request(asset["browser_download_url"], headers={"User-Agent": "MotorLocal-Updater"})
                with urllib.request.urlopen(req, timeout=120) as response, archive.open("wb") as out:
                    shutil.copyfileobj(response, out)
                self.set_status("Comprobando el paquete descargado…")
                extracted = tmp / "package"
                extracted.mkdir()
                with zipfile.ZipFile(archive) as zf:
                    for member in zf.infolist():
                        dest = (extracted / member.filename).resolve()
                        if extracted.resolve() not in dest.parents and dest != extracted.resolve():
                            raise RuntimeError("El paquete contiene una ruta no válida; se cancela la actualización.")
                    zf.extractall(extracted)
                if not (extracted / APP_NAME).is_file():
                    raise RuntimeError("El ZIP no contiene MotorLocal.exe en la raíz.")
                self.set_status("Cerrando MotorLocal…")
                subprocess.run(["taskkill", "/IM", APP_NAME, "/T", "/F"], capture_output=True, timeout=20)
                time.sleep(1)
                backup = STATE_DIR / ("respaldo-" + time.strftime("%Y%m%d-%H%M%S"))
                backup.mkdir(parents=True, exist_ok=True)
                self.set_status("Creando copia de seguridad…")
                for item in target.iterdir():
                    if item.name in PRESERVE_NAMES or item.resolve() == STATE_DIR.resolve():
                        continue
                    dest = backup / item.name
                    if item.is_dir(): shutil.copytree(item, dest, dirs_exist_ok=True)
                    elif item.is_file(): shutil.copy2(item, dest)
                self.set_status("Instalando los archivos nuevos…")
                for item in extracted.iterdir():
                    dest = target / item.name
                    if item.name in PRESERVE_NAMES:
                        continue
                    if dest.is_dir():
                        shutil.rmtree(dest)
                    elif dest.exists():
                        dest.unlink()
                    if item.is_dir(): shutil.copytree(item, dest)
                    else: shutil.copy2(item, dest)
                (STATE_DIR / "last_release.json").write_text(json.dumps({"tag": release.get("tag_name"), "published_at": release.get("published_at"), "asset": ASSET_NAME}, indent=2), encoding="utf-8")
            self.root.after(0, lambda: messagebox.showinfo("Actualización terminada", "MotorLocal se ha actualizado correctamente.\n\nPuedes abrirlo de nuevo.\nLa copia anterior está guardada en: " + str(backup)))
            self.set_status("Actualización completada.")
        except Exception as exc:
            self.root.after(0, lambda e=str(exc): messagebox.showerror("No se pudo actualizar", e + "\n\nNo se han eliminado tus datos."))
            self.set_status("La actualización no se ha completado.")
        finally:
            self.root.after(0, lambda: self.button.configure(state="normal"))

if __name__ == "__main__":
    root = tk.Tk()
    Updater(root)
    root.mainloop()
