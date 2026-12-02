from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import *
from motorlocal.config import ensure_data_layout
from motorlocal.infrastructure.database.manager import DatabaseManager
from motorlocal.core.image_importer import ImageImporter
from motorlocal.core.visual_library import VisualLibrary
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
        self.hair = None  # La base especializada se abre solo al entrar en la clasificación

        base = QWidget()
        self.setCentralWidget(base)
        lay = QVBoxLayout(base)
        bar = QHBoxLayout()
        self.btn = QPushButton("Importar fotografías")
        self.classify = QPushButton("Editar máscara / Clasificar Pelo")
        self.refresh = QPushButton("Actualizar")
        for button in (self.btn, self.classify, self.refresh):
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
        self.load()

    def load(self):
        self.list.clear()
        for row in self.library.list_images():
            item = QListWidgetItem(f"{row['original_name']} ({row['width']}×{row['height']})")
            item.setData(Qt.ItemDataRole.UserRole, row["image_id"])
            self.list.addItem(item)
        self.status.setText(f"{self.list.count()} imágenes · {self.root}")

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
        form = QFormLayout(dialog)
        fields = {}
        options = {
            "Color": ["No especificado", "Negro", "Castaño oscuro", "Castaño medio", "Castaño claro", "Rubio", "Pelirrojo", "Canoso", "Fantasía", "Personalizado"],
            "Longitud": ["No especificado", "Rapado", "Corto", "A los hombros", "Media espalda", "Largo", "Muy largo"],
            "Textura": ["No especificado", "Liso", "Ondulado", "Rizado", "Muy rizado", "Afro", "Mixto"],
            "Flequillo": ["No especificado", "Sin flequillo", "Recto", "De cortina", "Lateral", "Abierto", "Microflequillo"],
            "Peinado": ["No especificado", "Suelto", "Coleta alta", "Coleta baja", "Moño", "Semirrecogido", "Trenzado", "Ondas", "Bob", "Pixie", "Wolf cut"],
        }
        for name, values in options.items():
            combo = QComboBox()
            combo.addItems(values)
            fields[name] = combo
            form.addRow(name, combo)
        notes = QLineEdit()
        form.addRow("Notas", notes)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            attrs = {key: value.currentText() for key, value in fields.items() if value.currentIndex() != 0}
            if not attrs:
                QMessageBox.warning(self, "Sin datos", "Selecciona alguna característica.")
                return
            if self.hair is None:\n                self.hair = HairService(self.dbs.module("pelo"))\n            self.hair.save(image_id, attrs, notes.text(), editor.saved_paths["mask"], editor.saved_paths["crop"])
            QMessageBox.information(
                self, "Guardado",
                "Referencia de Pelo guardada.\n\nMáscara y recorte:\n"
                + editor.saved_paths["mask"] + "\n" + editor.saved_paths["crop"]
            )

    def closeEvent(self, event):
        self.dbs.close()
        super().closeEvent(event)
