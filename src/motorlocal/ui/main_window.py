from uuid import uuid4
from pathlib import Path
import shutil
from PySide6.QtCore import Qt
import json
from motorlocal.ui.exam_dialog import ExamResultDialog, ExamWorker
from motorlocal.ui.window_utils import fit_and_center_window, center_dialog_on_parent
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import *
from motorlocal.config import ensure_data_layout
from motorlocal.infrastructure.database.manager import DatabaseManager
from motorlocal.core.image_importer import ImageImporter
from motorlocal.core.visual_library import VisualLibrary
from motorlocal.core.catalog_loader import CatalogError, load_catalog
from motorlocal.modules.pelo.service import HairService
from motorlocal.modules.pelo.mask_editor import HairMaskEditor


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("MotorLocal 0.1 — Pelo")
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
        bar = QHBoxLayout()
        self.btn = QPushButton("Importar fotografías")
        self.classify = QPushButton("Editar máscara / Clasificar Pelo")
        self.refresh = QPushButton("Actualizar")
        self.reset_test_data = QPushButton("Reiniciar datos de prueba")
        self.exam_button = QPushButton("Examen local")
        self.exam_worker = None
        for button in (self.btn, self.classify, self.refresh, self.reset_test_data, self.exam_button):
            bar.addWidget(button)
        lay.addLayout(bar)

        split = QSplitter()
        self.list = QListWidget()
        self.preview = QLabel("Selecciona una imagen")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(320, 320)
        split.addWidget(self.list)
        split.addWidget(self.preview)
        lay.addWidget(split)
        self.status = QLabel(str(self.root))
        lay.addWidget(self.status)

        self.btn.clicked.connect(self.import_images)
        self.refresh.clicked.connect(self.load)
        self.list.currentItemChanged.connect(self.show_image)
        self.classify.clicked.connect(self.classify_image)
        self.reset_test_data.clicked.connect(self.reset_test_data_for_testing)
        self.exam_button.clicked.connect(self.run_local_exam)
        self.load()
        fit_and_center_window(self, 960, 620)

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
                mark = "✓ Clasificada"
                if feedback_count:
                    mark += " · 🧠 Aprendizaje confirmado"
            else:
                mark = "○ Pendiente de clasificar"
            item = QListWidgetItem(
                f"{mark}  |  {row['original_name']} ({row['width']}×{row['height']})"
            )
            item.setData(Qt.ItemDataRole.UserRole, image_id)
            item.setToolTip(
                "Tiene una o más fichas de Pelo clasificadas."
                if reference_count else
                "Está importada, pero todavía no tiene una ficha de Pelo."
            )
            self.list.addItem(item)
        self.status.setText(
            f"{self.list.count()} imágenes · ✓ Clasificadas: "
            f"{sum(1 for count, _ in classified.values() if count)} · "
            f"Pendientes: {sum(1 for row in image_rows if not classified.get(row['image_id'], (0, 0))[0])} · {self.root}"
        )

    def import_images(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Importar imágenes", "",
            "Imágenes (*.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff)"
        )
        added = duplicates = 0
        errors = []
        for path in paths:
            try:
                _, is_new = self.importer.import_image(path)
                added += int(is_new)
                duplicates += int(not is_new)
            except Exception as exc:
                errors.append(Path(path).name + ": " + str(exc))
        self.load()
        QMessageBox.information(
            self, "Importación",
            f"Nuevas: {added} · duplicadas: {duplicates}" +
            ("\n" + "\n".join(errors) if errors else "")
        )

    def show_image(self, item, previous=None):
        if not item:
            self.preview.clear()
            return
        pix = QPixmap(str(self.library.thumbnail(item.data(Qt.ItemDataRole.UserRole))))
        if not pix.isNull():
            self.preview.setPixmap(pix.scaled(
                self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            ))

    def classify_image(self):
        item = self.list.currentItem()
        if not item:
            QMessageBox.warning(self, "Selecciona imagen", "Selecciona primero una fotografía.")
            return
        image_id = item.data(Qt.ItemDataRole.UserRole)
        row = self.central.execute(
            "SELECT relative_path FROM images WHERE image_id=?", (image_id,)
        ).fetchone()
        if not row:
            QMessageBox.critical(self, "Imagen no encontrada", "No se localizó el original en la base central.")
            return
        original_path = self.root / row["relative_path"]
        editor = HairMaskEditor(original_path, self.root, image_id, self)
        if editor.exec() != QDialog.DialogCode.Accepted or not editor.saved_paths:
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("Características de Pelo")

        # Ventana amplia: previsualización fija a la izquierda y todos los
        # campos en una cuadrícula compacta a la derecha, sin scroll vertical.
        screen = self.screen()
        available = screen.availableGeometry() if screen else self.geometry()
        dialog_width = max(900, min(1600, available.width() - 36))
        dialog_height = max(560, min(820, available.height() - 48))
        dialog.resize(dialog_width, dialog_height)
        dialog.setMinimumSize(min(900, available.width() - 20), min(560, available.height() - 20))

        dialog_layout = QVBoxLayout(dialog)
        content_layout = QHBoxLayout()
        content_layout.setSpacing(12)

        preview_panel = QWidget()
        preview_panel.setFixedWidth(230)
        preview_layout = QVBoxLayout(preview_panel)
        preview_layout.setContentsMargins(4, 4, 4, 4)
        preview_layout.addWidget(QLabel("Fotografía original"))
        original_preview = QLabel()
        original_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        original_preview.setMinimumSize(210, 190)
        original_pixmap = QPixmap(str(original_path))
        if not original_pixmap.isNull():
            original_preview.setPixmap(original_pixmap.scaled(
                210, 190, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            ))
        preview_layout.addWidget(original_preview)
        preview_layout.addWidget(QLabel("Recorte de pelo que estás clasificando"))
        crop_preview = QLabel()
        crop_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        crop_preview.setMinimumSize(210, 220)
        crop_path = self.root / editor.saved_paths["crop"]
        crop_pixmap = QPixmap(str(crop_path))
        if not crop_pixmap.isNull():
            crop_preview.setPixmap(crop_pixmap.scaled(
                210, 220, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            ))
        else:
            crop_preview.setText("No se pudo cargar el recorte")
        preview_layout.addWidget(crop_preview, 1)
        preview_layout.addStretch(1)
        content_layout.addWidget(preview_panel)

        form_widget = QWidget()
        form = QGridLayout(form_widget)
        form.setContentsMargins(4, 4, 4, 4)
        form.setHorizontalSpacing(8)
        form.setVerticalSpacing(6)
        fields = {}
        custom_fields = {}
        cards = []
        catalog_dir = Path(__file__).resolve().parents[1] / "modules" / "pelo" / "catalogs"
        field_catalogs = [
            ("Color", "colores.json"),
            ("Longitud", "longitudes.json"),
            ("Textura", "texturas.json"),
            ("Flequillo", "flequillos.json"),
            ("Peinado", "peinados.json"),
            ("Corte", "cortes.json"),
            ("Recogido", "recogidos.json"),
            ("Coleta", "coletas.json"),
            ("Trenza", "trenzas.json"),
            ("Moño", "monos.json"),
            ("Capas y degradados", "capas_y_degradados.json"),
            ("Partición", "particiones.json"),
            ("Peluca o extensión", "pelucas_y_extensiones.json"),
            ("Accesorios", "accesorios.json"),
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
                catalog = load_catalog(catalog_dir / filename)
                combo = QComboBox()
                combo.addItem("No especificado")
                combo.addItems([item["label"] for item in catalog["items"]])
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
                cards.append(add_field_card(field_name, combo, custom))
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
            cards.append(add_field_card(field_name, combo))

        # Cuatro columnas por cuatro filas: todos los desplegables quedan
        # a la vista. Cada tarjeta usa etiqueta y desplegable en horizontal.
        columns = 4
        for index, card in enumerate(cards):
            form.addWidget(card, index // columns, index % columns)
        for column in range(columns):
            form.setColumnStretch(column, 1)
        content_layout.addWidget(form_widget, 1)
        dialog_layout.addLayout(content_layout, 1)
        notes = QLineEdit()
        notes.setPlaceholderText("Notas adicionales (opcional)")
        notes_row = QHBoxLayout()
        notes_row.addWidget(QLabel("Notas"))
        notes_row.addWidget(notes, 1)
        dialog_layout.addLayout(notes_row)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        dialog_layout.addWidget(buttons)
        center_dialog_on_parent(dialog, self)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            attrs = {}
            for key, value in fields.items():
                selected = value.currentText()
                if value.currentIndex() == 0:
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
                return
            if self.hair is None:
                self.hair = HairService(self.dbs.module("pelo"))
            self.hair.save(image_id, attrs, notes.text(), editor.saved_paths["mask"], editor.saved_paths["crop"])
            self.load()
            QMessageBox.information(
                self, "Guardado",
                "Referencia de Pelo guardada.\n\nMáscara y recorte:\n"
                + editor.saved_paths["mask"] + "\n" + editor.saved_paths["crop"]
            )

    def run_local_exam(self):
        # El examen trabaja sobre una fotografía que ya está en la biblioteca.
        # No abre el selector/importador de archivos: primero se selecciona
        # la imagen en la lista principal de MotorLocal.
        item = self.list.currentItem()
        if not item:
            QMessageBox.information(
                self,
                "Selecciona una fotografía",
                "Selecciona primero en la biblioteca la fotografía que quieres examinar.",
            )
            return

        image_id = item.data(Qt.ItemDataRole.UserRole)
        row = self.central.execute(
            "SELECT relative_path FROM images WHERE image_id=?", (image_id,)
        ).fetchone()
        if not row:
            QMessageBox.critical(
                self, "Imagen no encontrada",
                "No se localizó el original en la biblioteca de MotorLocal.",
            )
            return
        image_path = str(self.root / row["relative_path"])

        # El usuario delimita el cabello de la foto que quiere examinar.
        # No se analiza la imagen completa ni se usa el fondo como evidencia.
        exam_id = "exam_" + uuid4().hex[:12]
        editor = HairMaskEditor(Path(image_path), self.root, exam_id, self)
        if editor.exec() != QDialog.DialogCode.Accepted or not editor.saved_paths:
            return
        analysis_path = self.root / editor.saved_paths["crop"]

        try:
            hair_db = self.dbs.module("pelo")
            if self.hair is None:
                self.hair = HairService(hair_db)
            # Solo se comparan recortes de cabello guardados. Las fichas antiguas
            # sin crop_path no se consideran evidencia válida.
            hair_rows = hair_db.execute(
                "SELECT reference_id, attributes_json, crop_path FROM hair_references "
                "WHERE crop_path IS NOT NULL AND crop_path != ''"
            ).fetchall()
            references = []
            for row in hair_rows:
                crop_path = Path(row["crop_path"])
                if not crop_path.is_absolute():
                    crop_path = self.root / crop_path
                try:
                    attributes = json.loads(row["attributes_json"])
                except (TypeError, json.JSONDecodeError):
                    continue
                if crop_path.is_file() and isinstance(attributes, dict):
                    references.append({
                        "reference_id": row["reference_id"],
                        "path": str(crop_path),
                        "attributes": attributes,
                    })
        except Exception as exc:
            QMessageBox.critical(self, "No se pudo preparar el examen", str(exc))
            return

        if not references:
            QMessageBox.information(
                self,
                "Faltan recortes de referencia",
                "No hay referencias de Pelo con máscara y recorte guardados. "
                "Vuelve a clasificar algunas fotografías antes de realizar el examen.",
            )
            return

        self.exam_button.setEnabled(False)
        self.status.setText("Examen local: comparando recortes de cabello…")
        self.exam_worker = ExamWorker(
            str(analysis_path), references, self, display_path=image_path
        )
        self.exam_worker.exam_id = exam_id
        self.exam_worker.crop_path = str(analysis_path)
        self.exam_worker.result_ready.connect(self.show_vision_exam_result)
        self.exam_worker.error_ready.connect(self.show_vision_exam_error)
        self.exam_worker.finished.connect(self.vision_exam_finished)
        self.exam_worker.start()

    def show_vision_exam_result(self, result):
        if self.exam_worker is not None:
            dialog = ExamResultDialog(
                self.exam_worker.display_path,
                result,
                self,
                exam_id=self.exam_worker.exam_id,
                crop_path=self.exam_worker.crop_path,
            )
            if dialog.exec() == QDialog.DialogCode.Accepted and dialog.feedback_entries:
                try:
                    if self.hair is None:
                        self.hair = HairService(self.dbs.module("pelo"))
                    saved = self.hair.save_exam_feedback(
                        dialog.exam_id, dialog.crop_path, dialog.feedback_entries
                    )
                    learning_id = None
                    if dialog.use_learning_example.isChecked():
                        learning_id = self.hair.save_learning_example(
                            dialog.exam_id, dialog.crop_path, dialog.feedback_entries
                        )
                    message = f"Se han guardado {saved} correcciones confirmadas."
                    if learning_id:
                        message += "\nEl recorte corregido también se ha añadido como ejemplo para futuros exámenes."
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

    def closeEvent(self, event):
        self.dbs.close()
        super().closeEvent(event)
