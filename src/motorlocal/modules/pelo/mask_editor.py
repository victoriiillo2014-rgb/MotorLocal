from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageDraw
from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QImage, QPainter, QPixmap, QColor
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QSlider,
    QComboBox, QMessageBox, QWidget
)
from motorlocal.ui.window_utils import center_dialog_on_parent


class MaskCanvas(QWidget):
    """Canvas para pintar una máscara en coordenadas de la imagen original."""

    def __init__(self, image_path: Path, parent=None):
        super().__init__(parent)
        self.original = Image.open(image_path).convert("RGBA")
        self.mask = Image.new("L", self.original.size, 0)
        self._draw = ImageDraw.Draw(self.mask)
        self.brush = 28
        self.erase = False
        self._painting = False
        self._last = None
        self._undo = []
        self.setMinimumSize(520, 360)
        self.setMouseTracking(True)

    def _image_rect(self):
        iw, ih = self.original.size
        scale = min(self.width() / iw, self.height() / ih)
        w, h = int(iw * scale), int(ih * scale)
        x, y = (self.width() - w) // 2, (self.height() - h) // 2
        return x, y, w, h, scale

    def _point_to_image(self, point):
        x, y, w, h, scale = self._image_rect()
        px, py = point.x() - x, point.y() - y
        if px < 0 or py < 0 or px >= w or py >= h:
            return None
        return (int(px / scale), int(py / scale))

    def _snapshot(self):
        self._undo.append(self.mask.copy())
        if len(self._undo) > 20:
            self._undo.pop(0)

    def undo(self):
        if self._undo:
            self.mask = self._undo.pop()
            self._draw = ImageDraw.Draw(self.mask)
            self.update()

    def _stroke(self, a, b):
        value = 0 if self.erase else 255
        width = max(1, int(self.brush))
        self._draw.line([a, b], fill=value, width=width)
        r = width // 2
        for p in (a, b):
            self._draw.ellipse((p[0]-r, p[1]-r, p[0]+r, p[1]+r), fill=value)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            p = self._point_to_image(event.position().toPoint())
            if p is not None:
                self._snapshot()
                self._painting = True
                self._last = p
                self._stroke(p, p)
                self.update()

    def mouseMoveEvent(self, event):
        if self._painting:
            p = self._point_to_image(event.position().toPoint())
            if p is not None and self._last is not None:
                self._stroke(self._last, p)
                self._last = p
                self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._painting = False
            self._last = None

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#202329"))
        x, y, w, h, _ = self._image_rect()
        base = self.original.resize((w, h), Image.Resampling.LANCZOS)
        pix = QPixmap.fromImage(self._pil_to_qimage(base))
        painter.drawPixmap(x, y, pix)
        overlay = Image.new("RGBA", (w, h), (255, 40, 130, 0))
        small_mask = self.mask.resize((w, h), Image.Resampling.NEAREST)
        overlay.putalpha(small_mask.point(lambda v: int(v * 0.45)))
        opix = QPixmap.fromImage(self._pil_to_qimage(overlay))
        painter.drawPixmap(x, y, opix)
        painter.end()

    @staticmethod
    def _pil_to_qimage(image):
        image = image.convert("RGBA")
        data = image.tobytes("raw", "RGBA")
        return QImage(data, image.width, image.height, image.width * 4, QImage.Format.Format_RGBA8888).copy()


class HairMaskEditor(QDialog):
    """Editor de máscara y recorte de Pelo; conserva intacto el original."""

    def __init__(self, image_path: Path, data_root: Path, image_id: str, parent=None):
        super().__init__(parent)
        self.image_path = Path(image_path)
        self.data_root = Path(data_root)
        self.image_id = image_id
        self.saved_paths = None
        self.setWindowTitle("MotorLocal · Editor de máscara de Pelo")
        self.resize(940, 660)

        layout = QVBoxLayout(self)
        help_label = QLabel("Pinta sobre el cabello para marcarlo. Cambia a Borrador para quitar zonas.")
        layout.addWidget(help_label)
        self.canvas = MaskCanvas(self.image_path)
        layout.addWidget(self.canvas, 1)

        tools = QHBoxLayout()
        self.mode = QComboBox()
        self.mode.addItems(["Pincel · añadir máscara", "Borrador · quitar máscara"])
        self.mode.currentIndexChanged.connect(lambda i: setattr(self.canvas, "erase", i == 1))
        tools.addWidget(self.mode)
        tools.addWidget(QLabel("Tamaño del pincel"))
        self.size = QSlider(Qt.Orientation.Horizontal)
        self.size.setRange(3, 160)
        self.size.setValue(28)
        self.size.valueChanged.connect(lambda v: setattr(self.canvas, "brush", v))
        tools.addWidget(self.size, 1)
        self.undo_button = QPushButton("Deshacer")
        self.undo_button.clicked.connect(self.canvas.undo)
        tools.addWidget(self.undo_button)
        layout.addLayout(tools)

        actions = QHBoxLayout()
        clear = QPushButton("Borrar máscara completa")
        clear.clicked.connect(self.clear_mask)
        actions.addWidget(clear)
        actions.addStretch(1)
        cancel = QPushButton("Cancelar")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Guardar máscara y recorte")
        save.clicked.connect(self.save)
        actions.addWidget(cancel)
        actions.addWidget(save)
        layout.addLayout(actions)
        center_dialog_on_parent(self, parent)

    def clear_mask(self):
        self.canvas._snapshot()
        self.canvas.mask = Image.new("L", self.canvas.original.size, 0)
        self.canvas._draw = ImageDraw.Draw(self.canvas.mask)
        self.canvas.update()

    def save(self):
        bbox = self.canvas.mask.getbbox()
        if not bbox:
            QMessageBox.warning(self, "Máscara vacía", "Pinta primero la zona del cabello.")
            return
        token = uuid4().hex[:12]
        mask_dir = self.data_root / "BibliotecaVisual" / "Mascaras"
        crop_dir = self.data_root / "BibliotecaVisual" / "Recortes" / "Pelo"
        mask_dir.mkdir(parents=True, exist_ok=True)
        crop_dir.mkdir(parents=True, exist_ok=True)
        mask_path = mask_dir / f"{self.image_id}_{token}.png"
        crop_path = crop_dir / f"{self.image_id}_{token}.png"
        self.canvas.mask.save(mask_path, format="PNG")
        crop = self.canvas.original.crop(bbox)
        alpha = self.canvas.mask.crop(bbox)
        crop.putalpha(alpha)
        crop.save(crop_path, format="PNG")
        self.saved_paths = {
            "mask": mask_path.relative_to(self.data_root).as_posix(),
            "crop": crop_path.relative_to(self.data_root).as_posix(),
        }
        self.accept()
