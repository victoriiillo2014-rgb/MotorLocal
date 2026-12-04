from uuid import uuid4
import os
from pathlib import Path
from datetime import datetime
import shutil
from PySide6.QtCore import Qt, QTimer, QEvent
import json
from motorlocal.ui.exam_dialog import ExamResultDialog, ExamWorker
from motorlocal.ui.window_utils import fit_and_center_window, center_dialog_on_parent
from PySide6.QtGui import QPixmap, QStandardItemModel, QStandardItem
from PySide6.QtWidgets import *
from motorlocal.config import ensure_data_layout
from motorlocal.infrastructure.database.manager import DatabaseManager
from motorlocal.core.image_importer import ImageImporter
from motorlocal.core.image_hash import sha256_file
from motorlocal.core.hair_exam import exclude_same_source_references
from motorlocal.core.visual_library import VisualLibrary
from motorlocal.core.catalog_loader import CatalogError, load_catalog
from motorlocal.core.hair_rules import FALL_LOCATION_OPTIONS, PARENT_OPTIONS, filtered_options, is_field_applicable, normalize_attributes
from motorlocal.core.adapted_learning import (
    load_learning_catalogs, parse_adapted_response, prepare_adapted_package,
)
from motorlocal.core.figaro_library import (
    discover_figaro_library, inspect_figaro_library, format_figaro_report,
)
from motorlocal.modules.pelo.service import HairService
from motorlocal.modules.pelo.mask_editor import HairMaskEditor
from motorlocal.build_info import VERSION, BUILD_TIMESTAMP, BUILD_COMMIT


def _is_learning_card_complete(attributes: dict) -> bool:
    """Evita repetir el aprendizaje cuando la ficha ya aporta información suficiente."""
    if not isinstance(attributes, dict):
        return False
    normalized = normalize_attributes(attributes)
    ignored = {"", "no identificado", "no identificada", "no especificado", "no especificada", "no determinable"}
    populated = {
        key for key, value in normalized.items()
        if value is not None and str(value).strip().casefold() not in ignored
    }
    core = {"Color", "Longitud", "Textura", "Peinado"}
    return len(populated) >= 8 and len(populated.intersection(core)) >= 2


def copy_adapted_package_to_clipboard(package_dir: Path, prompt: str) -> None:
    """Copia los archivos del paquete (CF_HDROP) y el prompt (CF_UNICODETEXT)."""
    package_dir = Path(package_dir)
    files = [str(path.resolve()) for path in package_dir.iterdir() if path.is_file()]
    if not files:
        raise RuntimeError("La carpeta del paquete no contiene archivos.")

    if os.name != "nt":
        QApplication.clipboard().setText(prompt)
        raise OSError("La copia conjunta de archivos y texto está disponible en Windows.")

    import ctypes
    from ctypes import wintypes

    file_data = ("\0".join(files) + "\0\0").encode("utf-16le")

    class DROPFILES(ctypes.Structure):
        _fields_ = [
            ("pFiles", wintypes.DWORD),
            ("pt_x", wintypes.LONG),
            ("pt_y", wintypes.LONG),
            ("fNC", wintypes.BOOL),
            ("fWide", wintypes.BOOL),
        ]

    drop = DROPFILES(ctypes.sizeof(DROPFILES), 0, 0, False, True)
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.restype = wintypes.HGLOBAL
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    user32.SetClipboardData.restype = wintypes.HANDLE
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]

    hdrop = kernel32.GlobalAlloc(0x0002, ctypes.sizeof(drop) + len(file_data))
    htext = None
    if not hdrop:
        raise OSError("No se pudo reservar memoria para copiar los archivos.")
    try:
        pointer = kernel32.GlobalLock(hdrop)
        if not pointer:
            raise OSError("No se pudo preparar la lista de archivos.")
        ctypes.memmove(pointer, ctypes.byref(drop), ctypes.sizeof(drop))
        ctypes.memmove(pointer + ctypes.sizeof(drop), file_data, len(file_data))
        kernel32.GlobalUnlock(hdrop)

        text_data = (prompt + "\0").encode("utf-16le")
        htext = kernel32.GlobalAlloc(0x0002, len(text_data))
        if not htext:
            raise OSError("No se pudo reservar memoria para copiar el mensaje.")
        text_pointer = kernel32.GlobalLock(htext)
        if not text_pointer:
            raise OSError("No se pudo preparar el texto del mensaje.")
        ctypes.memmove(text_pointer, text_data, len(text_data))
        kernel32.GlobalUnlock(htext)

        if not user32.OpenClipboard(None):
            raise OSError("Windows no ha permitido abrir el portapapeles.")
        try:
            user32.EmptyClipboard()
            if not user32.SetClipboardData(15, hdrop):  # CF_HDROP
                raise OSError("No se pudieron copiar los archivos del paquete.")
            hdrop = None  # Windows pasa a ser propietario del bloque.
            if not user32.SetClipboardData(13, htext):  # CF_UNICODETEXT
                raise OSError("No se pudo copiar el texto del prompt.")
            htext = None
        finally:
            user32.CloseClipboard()
    finally:
        if hdrop:
            kernel32.GlobalFree(hdrop)
        if htext:
            kernel32.GlobalFree(htext)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"MotorLocal {VERSION} — Pelo")
        self.resize(960, 620)
        self.root = ensure_data_layout()
        self.dbs = DatabaseManager(self.root)
        self.central = self.dbs.central()
        self.importer = ImageImporter(self.root, self.central)
        self.library = VisualLibrary(self.root, self.central)
        self.hair = None  # Se abre al consultar los estados de clasificación y aprendizaje

        base = QWidget()
        self.setCentralWidget(base)
        lay = QVBoxLayout(base)
        lay.setContentsMargins(10, 10, 10, 8)
        lay.setSpacing(7)
        bar = QGridLayout()
        bar.setHorizontalSpacing(8)
        bar.setVerticalSpacing(6)
        self.btn = QPushButton("Importar fotografías")
        self.classify = QPushButton("Editar máscara / Clasificar Pelo")
        self.refresh = QPushButton("Actualizar")
        self.reset_test_data = QPushButton("Reiniciar datos de prueba")
        self.exam_button = QPushButton("Examen local")
        self.figaro_button = QPushButton("Biblioteca Figaro1K")
        self.exam_worker = None
        for index, button in enumerate((self.btn, self.classify, self.refresh, self.reset_test_data, self.exam_button, self.figaro_button)):
            button.setMinimumWidth(0)
            button.setMinimumHeight(34)
            bar.addWidget(button, 0, index)
        lay.addLayout(bar)

        # La biblioteca y la previsualización ocupan todo el espacio central
        # disponible, sin dejar una zona vacía bajo los controles.
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        self.list = QListWidget()
        self.list.setMinimumWidth(260)
        self.list.installEventFilter(self)
        self.preview = QLabel("Selecciona una imagen")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(300, 220)
        self.preview.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        split.addWidget(self.list)
        split.addWidget(self.preview)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 5)
        split.setSizes([420, 700])
        lay.addWidget(split, 1)
        self.delete_image_button = QPushButton("Borrar imagen seleccionada")
        self.delete_image_button.setEnabled(False)
        self.delete_image_button.setMaximumWidth(240)
        lay.addWidget(self.delete_image_button, 0, Qt.AlignmentFlag.AlignLeft)
        # Pie único y visible: recuento a la izquierda y versión/build a la derecha.
        # El fondo y el borde superior lo separan visualmente del contenido.
        footer = QFrame()
        footer.setObjectName("buildFooter")
        footer.setFrameShape(QFrame.Shape.NoFrame)
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(9, 4, 9, 4)
        footer_layout.setSpacing(12)

        self.status = QLabel("")
        self.status.setObjectName("libraryStatus")
        self.status.setWordWrap(False)
        self.status.setMinimumHeight(22)
        self.status.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self.status.setStyleSheet(
            "QLabel { color: palette(text); font-size: 10px; }"
        )
        if BUILD_TIMESTAMP:
            try:
                built = datetime.fromisoformat(BUILD_TIMESTAMP.replace("Z", "+00:00"))
                build_date = built.astimezone().strftime("%d/%m/%Y %H:%M:%S")
            except ValueError:
                build_date = BUILD_TIMESTAMP
        else:
            build_date = "compilación de desarrollo"
        self.build_info = QLabel(
            f"Versión {VERSION} · {build_date} · Compilación {BUILD_COMMIT[:7]}"
        )
        self.build_info.setObjectName("buildInfo")
        self.build_info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.build_info.setMinimumHeight(22)
        self.build_info.setWordWrap(False)
        self.build_info.setSizePolicy(
            QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed
        )
        self.build_info.setStyleSheet(
            "QLabel { color: palette(text); font-size: 10px; font-weight: 600; }"
        )
        footer_layout.addWidget(self.status, 1)
        footer_layout.addWidget(self.build_info, 0, Qt.AlignmentFlag.AlignRight)
        footer.setStyleSheet(
            "QFrame#buildFooter { background-color: palette(alternate-base); "
            "border-top: 1px solid palette(mid); }"
        )
        lay.addWidget(footer, 0)
        self._preview_original = QPixmap()

        self.btn.clicked.connect(self.import_images)
        self.refresh.clicked.connect(self.load)
        self.list.currentItemChanged.connect(self.show_image)
        self.list.currentItemChanged.connect(
            lambda item, _previous=None: self.delete_image_button.setEnabled(item is not None)
        )
        self.delete_image_button.clicked.connect(self.delete_selected_image)
        self.classify.clicked.connect(lambda: self.classify_image())
        self.reset_test_data.clicked.connect(self.reset_test_data_for_testing)
        self.exam_button.clicked.connect(self.run_local_exam)
        self.figaro_button.clicked.connect(self.inspect_external_figaro)
        self.load()
        QTimer.singleShot(0, self.prompt_pending_images)
        fit_and_center_window(self, 960, 620)
        # La ventana principal ocupa desde el inicio toda el área útil del monitor.
        self.setWindowState(self.windowState() | Qt.WindowState.WindowMaximized)

    def load(self):
        self.list.clear()
        classified = {}
        try:
            hair_db = self.dbs.module("pelo")
            if self.hair is None:
                self.hair = HairService(hair_db)
            status_rows = hair_db.execute(
                """
                SELECT hr.image_id,
                       COUNT(DISTINCT hr.reference_id) AS reference_count,
                       COUNT(DISTINCT hf.feedback_id) AS feedback_count
                FROM hair_references hr
                LEFT JOIN hair_exam_feedback hf ON hf.reference_id = hr.reference_id
                GROUP BY hr.image_id
                """
            ).fetchall()
            classified = {
                row["image_id"]: (
                    int(row["reference_count"] or 0),
                    int(row["feedback_count"] or 0),
                )
                for row in status_rows
            }
        except Exception as exc:
            self.status.setText(f"No se pudo consultar el aprendizaje de Pelo: {exc}")

        image_rows = self.library.list_images()
        for row in image_rows:
            image_id = row["image_id"]
            reference_count, feedback_count = classified.get(image_id, (0, 0))
            if reference_count:
                mark = "✓ Verificada"
                if feedback_count:
                    mark += " · 🧠 Corregida / aprendizaje confirmado"
            else:
                mark = "○ Pendiente de revisar"
            item = QListWidgetItem(
                f"{mark}  |  {row['original_name']} ({row['width']}×{row['height']})"
            )
            item.setData(Qt.ItemDataRole.UserRole, image_id)
            item.setToolTip(
                "Fotografía revisada y guardada como referencia de Pelo."
                if reference_count else
                "Está importada, pero todavía no ha sido revisada y clasificada."
            )
            self.list.addItem(item)
        self.status.setText(
            f"{self.list.count()} fotografías · "
            f"Verificadas: {sum(1 for count, _ in classified.values() if count)} · "
            f"Pendientes: {sum(1 for row in image_rows if not classified.get(row['image_id'], (0, 0))[0])}"
        )

    def eventFilter(self, watched, event):
        # Supr borra directamente la fotografía seleccionada en la lista.
        if watched is self.list and event.type() == QEvent.Type.KeyPress:
            if event.key() == Qt.Key.Key_Delete:
                if self.list.currentItem() is not None:
                    self.delete_selected_image(confirm=False)
                return True
        return super().eventFilter(watched, event)

    def delete_selected_image(self, confirm=True):
        item = self.list.currentItem()
        if item is None:
            return
        image_id = item.data(Qt.ItemDataRole.UserRole)
        if confirm:
            confirmation = QMessageBox(
                QMessageBox.Icon.Warning,
                "Borrar imagen importada",
                "Se eliminará esta imagen de la biblioteca de MotorLocal, junto con su miniatura, "
                "máscaras, recortes y ficha de Pelo asociada. No se tocará el archivo original "
                "que tengas fuera de MotorLocal ni las demás imágenes.\\n\\n¿Quieres continuar?",
                parent=self,
            )
            confirm_button = confirmation.addButton(
                "Confirmar", QMessageBox.ButtonRole.AcceptRole
            )
            cancel_button = confirmation.addButton(
                "Cancelar", QMessageBox.ButtonRole.RejectRole
            )
            confirmation.setDefaultButton(confirm_button)
            confirmation.setEscapeButton(cancel_button)
            confirmation.exec()
            # Intro confirma; Escape, la X y Cancelar conservan la fotografía.
            if confirmation.clickedButton() is not confirm_button:
                return
        try:
            hair_db = self.dbs.module("pelo")
            refs = hair_db.execute(
                "SELECT reference_id, mask_path, crop_path FROM hair_references WHERE image_id=?",
                (image_id,),
            ).fetchall()
            reference_ids = [row["reference_id"] for row in refs]
            targets = []
            image_row = self.central.execute(
                "SELECT relative_path FROM images WHERE image_id=?", (image_id,)
            ).fetchone()
            if image_row:
                targets.append(self.root / image_row["relative_path"])
            targets.append(self.library.thumbnail(image_id))
            for row in refs:
                for key in ("mask_path", "crop_path"):
                    if row[key]:
                        path_value = Path(row[key])
                        targets.append(path_value if path_value.is_absolute() else self.root / path_value)

            # Primero se eliminan registros propios de esta imagen; los ejemplos
            # creados por exámenes (image_id exam_...) y sus recortes se conservan.
            if reference_ids:
                placeholders = ",".join("?" for _ in reference_ids)
                hair_db.execute(
                    f"DELETE FROM hair_exam_feedback WHERE reference_id IN ({placeholders})",
                    reference_ids,
                )
            hair_db.execute("DELETE FROM hair_references WHERE image_id=?", (image_id,))
            hair_db.commit()
            self.central.execute("DELETE FROM images WHERE image_id=?", (image_id,))
            self.central.commit()

            root_resolved = self.root.resolve()
            for target in targets:
                try:
                    resolved = target.resolve()
                    if resolved.is_file() and resolved.is_relative_to(root_resolved):
                        resolved.unlink()
                except (OSError, RuntimeError):
                    continue
            self.load()
            self.preview.clear()
            self.preview.setText("Selecciona una imagen")
            QMessageBox.information(self, "Imagen eliminada", "La imagen y sus datos internos asociados se han eliminado.")
        except Exception as exc:
            QMessageBox.critical(self, "No se pudo borrar la imagen", str(exc))

    def import_images(self):
        # El usuario elige primero si quiere importar una carpeta completa
        # (incluidas sus subcarpetas) o fotografías sueltas.
        choice = QMessageBox(self)
        choice.setWindowTitle("Importar fotografías")
        choice.setText("¿Qué deseas importar?")
        folder_button = choice.addButton(
            "Seleccionar carpeta", QMessageBox.ButtonRole.ActionRole
        )
        files_button = choice.addButton(
            "Seleccionar ficheros sueltos", QMessageBox.ButtonRole.ActionRole
        )
        choice.addButton(QMessageBox.StandardButton.Cancel)
        choice.exec()
        selected = choice.clickedButton()
        if selected is folder_button:
            folder = QFileDialog.getExistingDirectory(
                self, "Selecciona la carpeta de fotografías", ""
            )
            if not folder:
                return
            supported = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}
            paths = sorted(
                (path for path in Path(folder).rglob("*")
                 if path.is_file() and path.suffix.lower() in supported),
                key=lambda path: (path.parent.as_posix().casefold(), path.name.casefold()),
            )
            display_names = {
                path: path.relative_to(folder).as_posix() for path in paths
            }
            empty_title = "Carpeta vacía"
            empty_message = (
                "No se han encontrado fotografías compatibles en esa carpeta ni en sus subcarpetas."
            )
        elif selected is files_button:
            filenames, _ = QFileDialog.getOpenFileNames(
                self,
                "Selecciona fotografías",
                "",
                "Imágenes (*.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff)",
            )
            if not filenames:
                return
            paths = sorted(
                (Path(name) for name in filenames),
                key=lambda path: (path.parent.as_posix().casefold(), path.name.casefold()),
            )
            display_names = {
                path: path.name for path in paths
            }
            empty_title = "Sin fotografías"
            empty_message = "No se han seleccionado fotografías compatibles."
        else:
            return

        if not paths:
            QMessageBox.information(self, empty_title, empty_message)
            return

        added = duplicates = already_known = incomplete = 0
        errors = []
        learning_queue = []
        queued_ids = set()
        known_names = []
        pending_names = []
        if self.hair is None:
            self.hair = HairService(self.dbs.module("pelo"))

        for path in paths:
            try:
                image_id, is_new = self.importer.import_image(path)
                added += int(is_new)
                duplicates += int(not is_new)
                if image_id in queued_ids:
                    continue

                existing = self.hair.db.execute(
                    "SELECT reference_id, attributes_json FROM hair_references "
                    "WHERE image_id=? ORDER BY created_at DESC LIMIT 1",
                    (image_id,),
                ).fetchone()
                if existing:
                    try:
                        attributes = json.loads(existing["attributes_json"] or "{}")
                    except (TypeError, json.JSONDecodeError):
                        attributes = {}
                    display_name = display_names[path]
                    if _is_learning_card_complete(attributes):
                        already_known += 1
                        known_names.append(display_name)
                    else:
                        incomplete += 1
                        pending_names.append(display_name + " (ficha incompleta)")
                        learning_queue.append((image_id, True))
                        queued_ids.add(image_id)
                else:
                    pending_names.append(display_names[path])
                    learning_queue.append((image_id, False))
                    queued_ids.add(image_id)
            except Exception as exc:
                errors.append(Path(path).name + ": " + str(exc))

        self.load()
        summary = (
            f"Fotografías encontradas: {len(paths)}\n"
            f"Nuevas en la biblioteca: {added} · Ya importadas: {duplicates}\n"
            f"Ya conocidas (ficha suficientemente completa): {already_known}\n"
            f"Pendientes de aprendizaje: {len(learning_queue)}"
        )
        if incomplete:
            summary += f"\nFichas existentes incompletas que se podrán completar: {incomplete}"
        def names_preview(items):
            shown = items[:8]
            result = "\n".join("  • " + name for name in shown)
            if len(items) > len(shown):
                result += f"\n  • … y {len(items) - len(shown)} más"
            return result
        if known_names:
            summary += "\n\nYa conocidas (se omitirán):\n" + names_preview(known_names)
        if pending_names:
            summary += "\n\nSe procesarán si aceptas:\n" + names_preview(pending_names)
        if errors:
            summary += "\n\nNo se pudieron importar:\n" + "\n".join(errors)
        if learning_queue:
            summary += (
                "\n\n¿Deseas continuar con el aprendizaje de las fotografías pendientes? "
                "Las ya conocidas se omitirán."
            )
            answer = QMessageBox.question(
                self, "Resumen de importación", summary,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if answer == QMessageBox.StandardButton.Yes:
                self.process_learning_queue(learning_queue)
        else:
            QMessageBox.information(self, "Resumen de importación", summary)

    def pending_image_ids(self):
        pending = []
        for index in range(self.list.count()):
            item = self.list.item(index)
            if "Pendiente de revisar" in item.text():
                pending.append(item.data(Qt.ItemDataRole.UserRole))
        return pending

    def prompt_pending_images(self):
        pending = self.pending_image_ids()
        if not pending:
            return
        answer = QMessageBox.question(
            self, "Fotografías pendientes",
            f"Hay {len(pending)} fotografías sin verificar. ¿Deseas revisarlas ahora?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.process_learning_queue([(image_id, False) for image_id in pending])

    def process_learning_queue(self, learning_queue):
        """Guía el aprendizaje de una tanda y permite retomarlo más tarde."""
        queue = list(learning_queue)
        for index, (image_id, update_existing) in enumerate(queue):
            saved = self.classify_image(image_id, update_existing=update_existing)
            self.load()
            if not saved:
                # Si se cancela una fotografía, se detiene la tanda.
                # Las nuevas que quedan sin clasificar seguirán pendientes
                # y se ofrecerán al volver a abrir MotorLocal.
                return
            if index < len(queue) - 1:
                remaining = len(queue) - index - 1
                answer = QMessageBox.question(
                    self,
                    "Siguiente fotografía",
                    f"Fotografía guardada. Quedan {remaining} fotografías de esta tanda. "
                    "¿Deseas hacer ahora el aprendizaje de la siguiente fotografía?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.Yes,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return

    def show_image(self, item, previous=None):
        if not item:
            self._preview_original = QPixmap()
            self.preview.clear()
            self.preview.setText("Selecciona una imagen")
            return
        row = self.central.execute(
            "SELECT relative_path FROM images WHERE image_id=?",
            (item.data(Qt.ItemDataRole.UserRole),),
        ).fetchone()
        self._preview_original = QPixmap(str(self.root / row["relative_path"])) if row else QPixmap()
        self._render_preview()

    def _render_preview(self):
        if self._preview_original.isNull():
            return
        available = self.preview.contentsRect().size()
        pix = self._preview_original
        if pix.width() > available.width() or pix.height() > available.height():
            pix = pix.scaled(
                available, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        self.preview.setPixmap(pix)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_preview_original"):
            self._render_preview()

    def classify_image(self, target_image_id=None, update_existing=False):
        if target_image_id is None:
            item = self.list.currentItem()
            if not item:
                QMessageBox.warning(self, "Selecciona imagen", "Selecciona primero una fotografía.")
                return False
            image_id = item.data(Qt.ItemDataRole.UserRole)
        else:
            image_id = target_image_id

        existing_reference = None
        if update_existing:
            if self.hair is None:
                self.hair = HairService(self.dbs.module("pelo"))
            existing_reference = self.hair.db.execute(
                "SELECT reference_id, attributes_json, notes, mask_path FROM hair_references "
                "WHERE image_id=? ORDER BY created_at DESC LIMIT 1",
                (image_id,),
            ).fetchone()

        row = self.central.execute(
            "SELECT relative_path FROM images WHERE image_id=?", (image_id,)
        ).fetchone()
        if not row:
            QMessageBox.critical(self, "Imagen no encontrada", "No se localizó el original en la base central.")
            return False
        original_path = self.root / row["relative_path"]
        initial_mask_path = None
        if existing_reference and existing_reference["mask_path"]:
            saved_mask = Path(existing_reference["mask_path"])
            initial_mask_path = saved_mask if saved_mask.is_absolute() else self.root / saved_mask
        editor = HairMaskEditor(
            original_path, self.root, image_id, self,
            initial_mask_path=initial_mask_path,
        )
        if editor.exec() != QDialog.DialogCode.Accepted or not editor.saved_paths:
            return False

        dialog = QDialog(self)
        dialog.setWindowTitle(
            "Características de Pelo · Revisar ficha existente"
            if existing_reference else "Características de Pelo"
        )

        # La ventana se adapta a la pantalla; el contenido puede desplazarse
        # cuando el monitor tiene poca resolución o escala alta de Windows.
        screen = self.screen()
        available = screen.availableGeometry() if screen else self.geometry()
        dialog_width = min(1400, available.width())
        dialog_height = min(820, available.height())
        dialog.resize(dialog_width, dialog_height)
        dialog.setMinimumSize(min(380, dialog_width), min(300, dialog_height))

        dialog_layout = QVBoxLayout(dialog)
        content_layout = QVBoxLayout()
        content_layout.setSpacing(8)

        preview_panel = QWidget()
        preview_layout = QHBoxLayout(preview_panel)
        preview_layout.setContentsMargins(4, 4, 4, 4)
        preview_layout.addWidget(QLabel("Fotografía original"))
        original_preview = QLabel()
        original_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        original_preview.setMinimumSize(100, 80)
        original_pixmap = QPixmap(str(original_path))
        if not original_pixmap.isNull():
            original_preview.setPixmap(original_pixmap.scaled(
                150, 115, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            ))
        preview_layout.addWidget(original_preview)
        preview_layout.addWidget(QLabel("Recorte de pelo que estás clasificando"))
        crop_preview = QLabel()
        crop_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        crop_preview.setMinimumSize(100, 80)
        crop_path = self.root / editor.saved_paths["crop"]
        crop_pixmap = QPixmap(str(crop_path))
        if not crop_pixmap.isNull():
            crop_preview.setPixmap(crop_pixmap.scaled(
                150, 115, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            ))
        else:
            crop_preview.setText("No se pudo cargar el recorte")
        preview_layout.addWidget(crop_preview, 1)
        content_layout.addWidget(preview_panel)

        form_widget = QWidget()
        form = QGridLayout(form_widget)
        form.setContentsMargins(4, 4, 4, 4)
        form.setHorizontalSpacing(8)
        form.setVerticalSpacing(6)
        fields = {}
        custom_fields = {}
        cards = []
        cards_by_field = {}
        catalog_dir = Path(__file__).resolve().parents[1] / "modules" / "pelo" / "catalogs"
        field_catalogs = [
            ("Color", "colores.json"),
            ("Tono fantasía", "tonos_fantasia.json"),
            ("Tonos de las mechas", "colores_mechas.json"),
            ("Color predominante", "colores_predominantes.json"),
            ("Longitud", "longitudes.json"),
            ("Textura", "texturas.json"),
            ("Flequillo", None),
            ("Tipo de flequillo", "flequillos.json"),
            ("Peinado", "peinados.json"),
            ("Corte", "cortes.json"),
            ("Recogido", "recogidos.json"),
            ("Coleta", "coletas.json"),
            ("Trenza", "trenzas.json"),
            ("Moño", "monos.json"),
            ("Capas y degradados", None),
            ("Tipo de capas y degradados", "capas_y_degradados.json"),
            ("Partición", "particiones.json"),
            ("Peluca o extensión", "pelucas_y_extensiones.json"),
            ("Accesorios", None),
            ("Tipo de accesorio", "accesorios.json"),
        ]

        def add_field_card(field_name, combo, custom=None):
            card = QWidget()
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(3, 3, 3, 3)
            card_layout.setSpacing(3)
            row_layout = QHBoxLayout()
            row_layout.setContentsMargins(0, 0, 0, 0)
            label = QLabel(field_name)
            label.setWordWrap(True)
            label.setMinimumWidth(76)
            label.setMaximumWidth(105)
            row_layout.addWidget(label)
            combo.setMinimumWidth(0)
            row_layout.addWidget(combo, 1)
            card_layout.addLayout(row_layout)
            if custom is not None:
                card_layout.addWidget(custom)
            return card

        try:
            for field_name, filename in field_catalogs:
                combo = QComboBox()
                combo.addItem("No especificado")
                if filename is None:
                    combo.addItems(PARENT_OPTIONS[field_name])
                else:
                    catalog = load_catalog(catalog_dir / filename)
                    options = [item["label"] for item in catalog["items"]]
                    options = filtered_options(field_name, options, {})
                    if field_name == "Peinado":
                        options.extend(["Coleta", "Trenza", "Moño"])
                    combo.addItems(options)
                custom = QLineEdit()
                custom.setPlaceholderText("Valor personalizado")
                custom.setVisible(False)
                combo.currentTextChanged.connect(
                    lambda text, edit=custom: edit.setVisible(
                        any(term in text.casefold() for term in ("personalizado", "otro", "otros"))
                    )
                )
                fields[field_name] = combo
                custom_fields[field_name] = custom
                card = add_field_card(field_name, combo, custom)
                cards.append(card)
                cards_by_field[field_name] = card
        except CatalogError as exc:
            QMessageBox.critical(self, "Error de catálogo", str(exc))
            return

        volume_catalog = load_catalog(catalog_dir / "volumen_y_acabados.json")
        volume_labels = [item["label"] for item in volume_catalog["items"]]
        volume_options = ["No especificado"] + [label for label in volume_labels if label in {"Bajo", "Medio", "Alto", "Muy alto"}]
        finish_options = ["No especificado"] + [label for label in volume_labels if label not in {"Bajo", "Medio", "Alto", "Muy alto"}]
        for field_name, values in (("Volumen", volume_options), ("Acabado", finish_options)):
            combo = QComboBox()
            combo.addItems(values)
            fields[field_name] = combo
            card = add_field_card(field_name, combo)
            cards.append(card)
            cards_by_field[field_name] = card

        # Dirección y ubicación exacta son campos independientes y admiten varias selecciones.
        # La dirección es aplicable a cualquier peinado si se ve hacia dónde cae.
        fall_fields = (
            (
                "Dirección de la caída",
                [
                    "Por delante · lado izquierdo de la imagen",
                    "Por delante · lado derecho de la imagen",
                    "Por delante · ambos lados",
                    "Por la espalda",
                ],
                True,
            ),
            ("Ubicación exacta de la caída", FALL_LOCATION_OPTIONS, True),
        )

        class MultiSelectComboBox(QComboBox):
            """Desplegable con casillas: permite combinar varias ubicaciones."""
            def __init__(self, options, parent=None):
                super().__init__(parent)
                self._keep_open = False
                self.setEditable(True)
                self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
                self.setPlaceholderText("Selecciona una o varias ubicaciones")
                self._model = QStandardItemModel(self)
                self.setModel(self._model)
                self._options = set(options)
                for option in options:
                    item = QStandardItem(option)
                    item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable)
                    item.setData(Qt.CheckState.Unchecked, Qt.ItemDataRole.CheckStateRole)
                    self._model.appendRow(item)
                self.view().pressed.connect(self._keep_popup_open)
                self._model.itemChanged.connect(lambda _item: self._refresh_text())
                self.lineEdit().setPlaceholderText("Selecciona varias ubicaciones")
                self.setMinimumHeight(30)

            def hidePopup(self):
                if self._keep_open:
                    self._keep_open = False
                    return
                super().hidePopup()

            def _keep_popup_open(self, _index):
                # El delegado de Qt alterna la casilla; solo evitamos que
                # cierre el desplegable para permitir marcar varias ubicaciones.
                self._keep_open = True

            def _refresh_text(self):
                typed = [
                    part.strip() for part in self.currentText().split(";")
                    if part.strip() and part.strip() not in self._options
                ]
                selected = [
                    self._model.item(i).text()
                    for i in range(self._model.rowCount())
                    if self._model.item(i).checkState() == Qt.CheckState.Checked
                ]
                self.setCurrentIndex(-1)
                self.lineEdit().setText("; ".join(selected + typed))

            def selected_values(self):
                checked = [
                    self._model.item(i).text()
                    for i in range(self._model.rowCount())
                    if self._model.item(i).checkState() == Qt.CheckState.Checked
                ]
                typed = [
                    part.strip() for part in self.currentText().split(";")
                    if part.strip() and part.strip() not in self._options
                ]
                return checked + typed

            def set_selected_values(self, value):
                parts = [part.strip() for part in str(value or "").split(";") if part.strip()]
                matched = set(parts)
                for i in range(self._model.rowCount()):
                    item = self._model.item(i)
                    item.setCheckState(
                        Qt.CheckState.Checked if item.text() in matched else Qt.CheckState.Unchecked
                    )
                unmatched = [part for part in parts if part not in self._options]
                checked = [
                    self._model.item(i).text()
                    for i in range(self._model.rowCount())
                    if self._model.item(i).checkState() == Qt.CheckState.Checked
                ]
                self.lineEdit().setText("; ".join(checked + unmatched))

        for field_name, options, allow_free_text in fall_fields:
            if field_name in {"Dirección de la caída", "Ubicación exacta de la caída"}:
                combo = MultiSelectComboBox(options)
            else:
                combo = QComboBox()
                combo.addItem("No especificado")
                combo.addItems(options)
                if allow_free_text:
                    combo.setEditable(True)
                    combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
                    combo.setPlaceholderText("Selecciona o describe la dirección de la caída")
            fields[field_name] = combo
            card = add_field_card(field_name, combo)
            cards.append(card)
            cards_by_field[field_name] = card

        def update_category_visibility(*_args):
            current = {name: combo.currentText() for name, combo in fields.items()
                       if combo.currentIndex() > 0}
            for name, card in cards_by_field.items():
                card.setVisible(is_field_applicable(name, current))

        for name, combo in fields.items():
            if name in {"Color", "Tono fantasía", "Tonos de las mechas", "Flequillo", "Capas y degradados", "Accesorios", "Peinado"}:
                combo.currentTextChanged.connect(update_category_visibility)

        # Al reabrir una foto duplicada, cargar la ficha existente como punto
        # de partida: se corrige lo aprendido en lugar de empezar desde cero.
        existing_attributes = {}
        if existing_reference:
            try:
                existing_attributes = json.loads(existing_reference["attributes_json"] or "{}")
            except (TypeError, json.JSONDecodeError):
                existing_attributes = {}
            if isinstance(existing_attributes, dict):
                for field_name, saved_value in existing_attributes.items():
                    combo = fields.get(field_name)
                    if combo is None or saved_value is None:
                        continue
                    saved_text = str(saved_value)
                    if field_name in {"Dirección de la caída", "Ubicación exacta de la caída"}:
                        combo.set_selected_values(saved_text)
                        continue
                    index = combo.findText(saved_text, Qt.MatchFlag.MatchFixedString)
                    if index < 0:
                        combo.addItem(saved_text)
                        index = combo.count() - 1
                    combo.setCurrentIndex(index)
        update_category_visibility()

        # Dos columnas para mantener controles legibles en pantallas estrechas.
        # El formulario queda dentro del desplazamiento vertical, sin ocultar acciones.
        columns = 2
        for index, card in enumerate(cards):
            form.addWidget(card, index // columns, index % columns)
        for column in range(columns):
            form.setColumnStretch(column, 1)
        content_layout.addWidget(form_widget)
        content_container = QWidget()
        content_container.setLayout(content_layout)
        content_scroll = QScrollArea(dialog)
        content_scroll.setWidgetResizable(True)
        content_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        content_scroll.setWidget(content_container)
        dialog_layout.addWidget(content_scroll, 1)
        notes = QLineEdit()
        notes.setPlaceholderText("Notas adicionales (opcional)")
        if existing_reference:
            notes.setText(existing_reference["notes"] or "")
        notes_row = QHBoxLayout()
        notes_row.addWidget(QLabel("Notas"))
        notes_row.addWidget(notes, 1)
        dialog_layout.addLayout(notes_row)

        # Aprendizaje adaptado: el análisis se realiza fuera de MotorLocal.
        # Aquí solo se prepara el paquete y se relaciona el texto pegado con el catálogo.
        adapted_box = QGroupBox("Aprendizaje adaptado")
        adapted_layout = QVBoxLayout(adapted_box)
        adapted_actions = QHBoxLayout()
        adapted_button = QPushButton("Adaptado · Preparar foto y mensaje")
        adapted_button.setToolTip(
            "Crea una carpeta con la foto original, el recorte de pelo y el prompt completo."
        )
        adapted_status = QLabel("Prepara el paquete, envíame las imágenes y pega aquí mi respuesta.")
        adapted_status.setWordWrap(True)
        adapted_actions.addWidget(adapted_button)
        adapted_actions.addWidget(adapted_status, 1)
        adapted_layout.addLayout(adapted_actions)
        adapted_response = QPlainTextEdit()
        adapted_response.setPlaceholderText(
            "Pega aquí el análisis recibido. Ejemplos: «Flequillo recto», "
            "«Textura ondulada», «Coleta alta»..."
        )
        adapted_response.setMaximumHeight(105)
        adapted_layout.addWidget(adapted_response)
        interpret_button = QPushButton("Interpretar respuesta y marcar casillas")
        adapted_layout.addWidget(interpret_button)
        dialog_layout.addWidget(adapted_box)

        def prepare_adapted():
            try:
                folder = prepare_adapted_package(
                    self.root, original_path, crop_path, catalog_dir
                )
                prompt_path = folder / "mensaje.txt"
                prompt = prompt_path.read_text(encoding="utf-8")
                # Igual que en Cambiador: archivos reales y texto del prompt
                # en formatos distintos del mismo portapapeles de Windows.
                try:
                    copy_adapted_package_to_clipboard(folder, prompt)
                    adapted_status.setText(
                        f"Paquete creado: {folder} · Fotos, mensaje.txt y prompt copiados. "
                        "Pégalos juntos en el chat."
                    )
                except Exception as copy_error:
                    adapted_status.setText(
                        f"Paquete creado en {folder}, pero no se pudo copiar al portapapeles."
                    )
                    QMessageBox.warning(
                        dialog, "Paquete preparado",
                        f"Los archivos están guardados en:\\n{folder}\\n\\n"
                        f"No se pudieron copiar juntos al portapapeles:\\n{copy_error}"
                    )

                prompt_dialog = QDialog(dialog)
                prompt_dialog.setWindowTitle("Mensaje de análisis · Copiado")
                prompt_dialog.setSizeGripEnabled(True)
                prompt_layout = QVBoxLayout(prompt_dialog)
                prompt_layout.setContentsMargins(12, 12, 12, 12)
                prompt_layout.setSpacing(8)
                prompt_layout.addWidget(QLabel(
                    "Se han copiado al mismo portapapeles los archivos foto_original, recorte_pelo y "
                    "mensaje.txt, además del texto completo del prompt. Pulsa Ctrl+V en Google/ChatGPT "
                    "para pegarlos juntos. Comprueba que las dos fotos aparecen como adjuntos:"
                ))
                folder_label = QLabel(str(folder))
                folder_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                folder_label.setWordWrap(True)
                prompt_layout.addWidget(folder_label)
                prompt_view = QPlainTextEdit()
                prompt_view.setReadOnly(True)
                prompt_view.setPlainText(prompt)
                prompt_view.setMinimumHeight(180)
                prompt_layout.addWidget(prompt_view, 1)
                prompt_buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
                copy_again = prompt_buttons.addButton(
                    "Copiar archivos y mensaje otra vez", QDialogButtonBox.ButtonRole.ActionRole
                )
                def copy_package_again():
                    try:
                        copy_adapted_package_to_clipboard(folder, prompt)
                        adapted_status.setText(
                            f"Fotos, mensaje.txt y prompt copiados otra vez desde: {folder}"
                        )
                    except Exception as copy_error:
                        QMessageBox.warning(
                            prompt_dialog, "No se pudo copiar el paquete",
                            f"La carpeta sigue preparada en:\\n{folder}\\n\\n{copy_error}"
                        )
                copy_again.clicked.connect(copy_package_again)
                prompt_buttons.rejected.connect(prompt_dialog.reject)
                prompt_buttons.clicked.connect(
                    lambda button: prompt_dialog.accept()
                    if button == prompt_buttons.button(QDialogButtonBox.StandardButton.Close)
                    else None
                )
                prompt_layout.addWidget(prompt_buttons)
                # Encajar la ventana en el área útil del monitor (sin obligar
                # a redimensionarla manualmente, incluso con escala de Windows).
                screen = prompt_dialog.screen() or dialog.screen() or self.screen()
                available = screen.availableGeometry() if screen else self.geometry()
                target_width = min(900, max(480, available.width() - 48))
                target_height = min(720, max(360, available.height() - 64))
                prompt_dialog.setMinimumSize(min(480, target_width), min(360, target_height))
                prompt_dialog.resize(target_width, target_height)
                center_dialog_on_parent(prompt_dialog, dialog)
                prompt_dialog.exec()
            except Exception as exc:
                QMessageBox.critical(dialog, "No se pudo preparar el análisis", str(exc))

        def import_adapted_response():
            try:
                catalogs = load_learning_catalogs(catalog_dir)
                attributes = parse_adapted_response(adapted_response.toPlainText(), catalogs)
                if not attributes:
                    QMessageBox.warning(
                        dialog, "No se encontraron características",
                        "No he encontrado parejas de categoría y valor que coincidan "
                        "con el catálogo. Comprueba que has pegado el análisis completo."
                    )
                    return
                applied = []
                for field_name, value in attributes.items():
                    combo = fields.get(field_name)
                    if combo is None:
                        continue
                    if field_name in {"Dirección de la caída", "Ubicación exacta de la caída"}:
                        combo.set_selected_values(value)
                        applied.append(f"{field_name}: {value}")
                        continue
                    index = combo.findText(value, Qt.MatchFlag.MatchFixedString)
                    if index >= 0:
                        combo.setCurrentIndex(index)
                        applied.append(f"{field_name}: {value}")
                    elif combo.isEditable():
                        # La ubicación exacta es texto libre: conservar la
                        # descripción completa de Google sin recortarla.
                        combo.setEditText(value)
                        applied.append(f"{field_name}: {value}")
                update_category_visibility()
                adapted_status.setText(
                    f"Casillas identificadas: {len(applied)} · Revisa el formulario antes de guardar."
                )
                QMessageBox.information(
                    dialog, "Análisis interpretado",
                    "MotorLocal ha marcado estas características:\n\n"
                    + "\n".join(applied)
                    + "\n\nRevisa las selecciones y pulsa Guardar para incorporarlas al aprendizaje."
                )
            except Exception as exc:
                QMessageBox.critical(dialog, "No se pudo interpretar la respuesta", str(exc))

        adapted_button.clicked.connect(prepare_adapted)
        interpret_button.clicked.connect(import_adapted_response)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        dialog_layout.addWidget(buttons)
        center_dialog_on_parent(dialog, self)
        # Mostrar el formulario completo aprovechando toda la pantalla.
        dialog.setWindowState(dialog.windowState() | Qt.WindowState.WindowMaximized)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            attrs = {}
            for key, value in fields.items():
                if isinstance(value, MultiSelectComboBox):
                    selected_values = value.selected_values()
                    if selected_values:
                        attrs[key] = "; ".join(selected_values)
                    continue
                selected = value.currentText().strip()
                # En controles editables puede haber texto escrito aunque no
                # exista un índice seleccionado. Solo se omite el placeholder.
                if not selected or (
                    key != "Ubicación exacta de la caída"
                    and value.currentIndex() == 0 and selected == value.itemText(0)
                ):
                    continue
                if key in custom_fields and any(term in selected.casefold() for term in ("personalizado", "otro", "otros")):
                    custom_value = custom_fields[key].text().strip()
                    if not custom_value:
                        QMessageBox.warning(self, "Falta valor", f"Completa el campo personalizado: {key}.")
                        return
                    attrs[key] = custom_value
                else:
                    attrs[key] = selected
            if not attrs:
                QMessageBox.warning(self, "Sin datos", "Selecciona alguna característica.")
                return False
            if self.hair is None:
                self.hair = HairService(self.dbs.module("pelo"))
            attrs = normalize_attributes(attrs)
            if existing_reference:
                self.hair.update(
                    existing_reference["reference_id"], attrs, notes.text(),
                    editor.saved_paths["mask"], editor.saved_paths["crop"],
                )
                message = "Ficha de Pelo actualizada. Se han conservado su identidad y las correcciones de aprendizaje asociadas."
            else:
                self.hair.save(
                    image_id, attrs, notes.text(),
                    editor.saved_paths["mask"], editor.saved_paths["crop"],
                )
                message = "Referencia de Pelo guardada."
            self.load()
            QMessageBox.information(
                self, "Guardado",
                message + "\n\nMáscara y recorte:\n"
                + editor.saved_paths["mask"] + "\n" + editor.saved_paths["crop"]
            )
            return True
        return False

    def run_local_exam(self):
        # El examen es independiente de la biblioteca: el usuario puede
        # seleccionar cualquier fotografía y MotorLocal la examina.
        image_path, _ = QFileDialog.getOpenFileName(
            self,
            "Examen local · Elige una fotografía para examinar",
            "",
            "Imágenes (*.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff)",
        )
        if not image_path:
            return
        try:
            source_sha256 = sha256_file(image_path)
        except OSError as exc:
            QMessageBox.critical(self, "No se pudo leer la fotografía", str(exc))
            return

        # Para evitar que el fondo contamine el análisis, se delimita el pelo
        # en el editor. Aquí no se piden características: eso lo hace el motor.
        exam_id = "exam_" + uuid4().hex[:12]
        editor = HairMaskEditor(Path(image_path), self.root, exam_id, self)
        if editor.exec() != QDialog.DialogCode.Accepted or not editor.saved_paths:
            return
        analysis_path = self.root / editor.saved_paths["crop"]

        try:
            hair_db = self.dbs.module("pelo")
            if self.hair is None:
                self.hair = HairService(hair_db)
            # Solo se comparan recortes de cabello guardados como referencias.
            hair_rows = hair_db.execute(
                "SELECT reference_id, image_id, attributes_json, crop_path, source_sha256 FROM hair_references "
                "WHERE crop_path IS NOT NULL AND crop_path != ''"
            ).fetchall()
            # Las referencias antiguas ligadas a una foto importada obtienen
            # su huella desde la base central; las nuevas la guardan directamente.
            image_hashes = {
                row["image_id"]: row["sha256"]
                for row in self.central.execute("SELECT image_id, sha256 FROM images").fetchall()
            }
            references = []
            for row in hair_rows:
                crop_path = Path(row["crop_path"])
                if not crop_path.is_absolute():
                    crop_path = self.root / crop_path
                try:
                    attributes = json.loads(row["attributes_json"])
                except (TypeError, json.JSONDecodeError):
                    continue
                reference_source_sha256 = row["source_sha256"] or image_hashes.get(row["image_id"])
                if crop_path.is_file() and isinstance(attributes, dict):
                    references.append({
                        "reference_id": row["reference_id"],
                        "source_sha256": reference_source_sha256,
                        "path": str(crop_path),
                        "attributes": attributes,
                    })
        except Exception as exc:
            QMessageBox.critical(self, "No se pudo preparar el examen", str(exc))
            return

        # Examen a ciegas: la foto actual nunca puede compararse consigo misma,
        # aunque ya se hubiera aprendido y exista una ficha previa.
        references = exclude_same_source_references(references, source_sha256)

        if not references:
            QMessageBox.information(
                self,
                "Faltan referencias",
                "Todavía no hay recortes de Pelo clasificados con los que comparar. "
                "Primero clasifica algunas fotografías desde la biblioteca.",
            )
            return

        self.exam_button.setEnabled(False)
        self.status.setText("Examen local: revisando la fotografía…")
        self.exam_worker = ExamWorker(
            str(analysis_path), references, self, display_path=image_path
        )
        self.exam_worker.exam_id = exam_id
        self.exam_worker.crop_path = str(analysis_path)
        self.exam_worker.source_sha256 = source_sha256
        self.exam_worker.result_ready.connect(self.show_vision_exam_result)
        self.exam_worker.error_ready.connect(self.show_vision_exam_error)
        self.exam_worker.finished.connect(self.vision_exam_finished)
        self.exam_worker.start()

    def show_vision_exam_result(self, result):
        if self.exam_worker is not None:
            # La pantalla de resultados muestra el mismo recorte de pelo
            # que comparó el motor y que se guardará como ejemplo aprendido.
            dialog = ExamResultDialog(
                self.exam_worker.crop_path,
                result,
                self,
                exam_id=self.exam_worker.exam_id,
                crop_path=self.exam_worker.crop_path,
                source_sha256=self.exam_worker.source_sha256,
            )
            if dialog.exec() == QDialog.DialogCode.Accepted and dialog.feedback_entries:
                try:
                    if self.hair is None:
                        self.hair = HairService(self.dbs.module("pelo"))
                    saved = self.hair.save_exam_feedback(
                        dialog.exam_id, dialog.crop_path, dialog.feedback_entries,
                    )
                    learning_id = self.hair.save_learning_example(
                        dialog.exam_id, dialog.crop_path, dialog.feedback_entries,
                        source_sha256=dialog.source_sha256,
                    )
                    message = f"Se han guardado {saved} correcciones confirmadas."
                    if learning_id:
                        message += "\nEl recorte se ha añadido como un ejemplo nuevo a la base de aprendizaje. Los ejemplos anteriores se conservan."
                    else:
                        message += "\nNo había características confirmadas suficientes para crear un ejemplo de aprendizaje."
                    self.load()
                    QMessageBox.information(self, "Aprendizaje guardado", message)
                except Exception as exc:
                    QMessageBox.critical(
                        self, "No se pudieron guardar las correcciones", str(exc)
                    )

    def show_vision_exam_error(self, message):
        QMessageBox.critical(self, "No se pudo completar el examen", message)

    def vision_exam_finished(self):
        self.exam_button.setEnabled(True)
        self.status.setText(f"{self.list.count()} imágenes · {self.root}")
        if self.exam_worker is not None:
            self.exam_worker.deleteLater()
            self.exam_worker = None

    def reset_test_data_for_testing(self):
        answer = QMessageBox.warning(
            self,
            "Reiniciar datos de prueba",
            "La biblioteca volverá a quedar vacía, como al iniciar el programa.\n\n"
            "Se eliminarán de MotorLocal las fotografías importadas (copias internas), "
            "miniaturas, máscaras, recortes y bases de datos de módulos. "
            "No se borrarán los archivos originales que tengas en otras carpetas, "
            "ni los catálogos del programa.\n\n¿Quieres continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            self.dbs.close()
            # Solo se eliminan los datos que la aplicación guarda en su propio directorio.
            for folder in (self.root / "BaseDatos", self.root / "BibliotecaVisual"):
                if folder.exists():
                    shutil.rmtree(folder)

            self.root = ensure_data_layout(self.root)
            self.dbs = DatabaseManager(self.root)
            self.central = self.dbs.central()
            self.importer = ImageImporter(self.root, self.central)
            self.library = VisualLibrary(self.root, self.central)
            self.hair = None
            self.load()
            self.preview.clear()
            self.preview.setText("Selecciona una imagen")
            QMessageBox.information(
                self,
                "Datos reiniciados",
                "MotorLocal está limpio y listo para empezar una nueva prueba.",
            )
        except Exception as exc:
            QMessageBox.critical(
                self,
                "No se pudo reiniciar",
                f"Hubo un problema al limpiar los datos:\n{exc}",
            )

    def inspect_external_figaro(self):
        """Muestra el estado de Figaro1K sin importar ni modificar sus archivos."""
        path = discover_figaro_library(self.root)
        if path is None:
            QMessageBox.information(
                self,
                "Biblioteca Figaro1K",
                "No he encontrado Figaro1K.\n\n"
                "Coloca la carpeta Figaro1K junto a MotorLocal.exe, con Train y Test dentro, "
                "o en Datos/Aprendizaje/AprendizajeAdaptado/BibliotecaExterna/.",
            )
            return
        report = inspect_figaro_library(path)
        message = format_figaro_report(report)
        if report.is_valid:
            QMessageBox.information(self, "Biblioteca Figaro1K · Validada", message)
        else:
            QMessageBox.warning(self, "Biblioteca Figaro1K · Revisar", message)

    def closeEvent(self, event):
        self.dbs.close()
        super().closeEvent(event)
