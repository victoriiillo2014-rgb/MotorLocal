from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageDraw
from PySide6.QtCore import Qt, QRect
from PySide6.QtGui import QImage, QPainter, QPixmap, QColor, QPen
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QSlider,
    QComboBox, QMessageBox, QWidget, QGridLayout, QSizePolicy
)
from motorlocal.ui.window_utils import center_dialog_on_parent


class MaskCanvas(QWidget):
    """Permite delimitar el pelo con un recuadro o dibujar una máscara precisa."""

    def __init__(self, image_path: Path, parent=None):
        super().__init__(parent)
        self.original = Image.open(image_path).convert("RGBA")
        self.mask = Image.new("L", self.original.size, 0)
        self._draw = ImageDraw.Draw(self.mask)
        self.brush = 28
        self.erase = False
        self.tool = "rectangle"
        self._painting = False
        self._last = None
        self._selection_start = None
        self.selection = None
        self._undo = []
        self.setMinimumSize(140, 100)
        self.setMouseTracking(True)

    def set_tool(self, tool):
        self.tool = tool
        self._painting = False
        self._last = None
        self.update()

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
        return int(px / scale), int(py / scale)

    def _snapshot(self):
        self._undo.append((self.mask.copy(), self.selection))
        if len(self._undo) > 20:
            self._undo.pop(0)

    def undo(self):
        if self._undo:
            self.mask, self.selection = self._undo.pop()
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
        if event.button() != Qt.MouseButton.LeftButton:
            return
        point = self._point_to_image(event.position().toPoint())
        if point is None:
            return
        self._snapshot()
        if self.tool == "rectangle":
            self._selection_start = point
            self.selection = (point[0], point[1], point[0], point[1])
        else:
            self._painting = True
            self._last = point
            self._stroke(point, point)
        self.update()

    def mouseMoveEvent(self, event):
        point = self._point_to_image(event.position().toPoint())
        if self.tool == "rectangle" and self._selection_start is not None and point is not None:
            x1, y1 = self._selection_start
            self.selection = (min(x1, point[0]), min(y1, point[1]),
                              max(x1, point[0]), max(y1, point[1]))
            self.update()
        elif self._painting and point is not None and self._last is not None:
            self._stroke(self._last, point)
            self._last = point
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._painting = False
            self._last = None
            self._selection_start = None
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#202329"))
        x, y, w, h, _ = self._image_rect()
        base = self.original.resize((w, h), Image.Resampling.LANCZOS)
        painter.drawPixmap(x, y, QPixmap.fromImage(self._pil_to_qimage(base)))
        overlay = Image.new("RGBA", (w, h), (255, 40, 130, 0))
        small_mask = self.mask.resize((w, h), Image.Resampling.NEAREST)
        overlay.putalpha(small_mask.point(lambda v: int(v * 0.38)))
        painter.drawPixmap(x, y, QPixmap.fromImage(self._pil_to_qimage(overlay)))
        if self.selection is not None:
            x1, y1, x2, y2 = self.selection
            iw, ih = self.original.size
            sx, sy = w / iw, h / ih
            rect = QRect(
                x + int(x1 * sx), y + int(y1 * sy),
                max(1, int((x2 - x1) * sx)), max(1, int((y2 - y1) * sy))
            )
            painter.setPen(QPen(QColor("#35e6a1"), 3, Qt.PenStyle.SolidLine))
            painter.drawRect(rect)
        painter.end()

    @staticmethod
    def _pil_to_qimage(image):
        image = image.convert("RGBA")
        data = image.tobytes("raw", "RGBA")
        return QImage(data, image.width, image.height, image.width * 4,
                      QImage.Format.Format_RGBA8888).copy()


class HairMaskEditor(QDialog):
    """Editor de selección del pelo; el original siempre permanece intacto."""

    def __init__(self, image_path: Path, data_root: Path, image_id: str, parent=None, initial_mask_path=None):
        super().__init__(parent)
        self.image_path = Path(image_path)
        self.data_root = Path(data_root)
        self.image_id = image_id
        self.saved_paths = None
        self.setWindowTitle("MotorLocal · Seleccionar zona del pelo")
        # Mostrar también minimizar y maximizar/restaurar en la barra de título.
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.WindowMaximizeButtonHint
        )
        screen = (parent.screen() if parent else None)
        available = screen.availableGeometry() if screen else None
        # El editor debe abrir en una ventana compacta, no maximizada:
        # así evitamos grandes zonas vacías y mantenemos los controles a la vista.
        width = min(980, available.width()) if available else 980
        height = min(640, available.height()) if available else 640
        self.resize(width, height)
        self.setMinimumSize(min(680, width), min(480, height))

        # Distribución como en el selector de imágenes del Cambiador:
        # herramientas arriba, acciones siempre abajo y fotografía en el área flexible.
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        help_label = QLabel(
            "Arrastra sobre la fotografía para dibujar un recuadro alrededor del pelo. "
            "Para más precisión, cambia a «Pincel» y marca solo el cabello."
        )
        help_label.setWordWrap(True)
        layout.addWidget(help_label)

        tools = QGridLayout()
        tools.setHorizontalSpacing(8)
        tools.setVerticalSpacing(6)
        self.tool = QComboBox()
        self.tool.addItem("Seleccionar recuadro", "rectangle")
        self.tool.addItem("Pincel · dibujar máscara", "brush")
        self.tool.currentIndexChanged.connect(
            lambda _index: self.canvas.set_tool(self.tool.currentData())
        )
        tools.addWidget(QLabel("Herramienta"), 0, 0)
        tools.addWidget(self.tool, 0, 1)
        self.mode = QComboBox()
        self.mode.addItems(["Pincel · añadir máscara", "Borrador · quitar máscara"])
        self.mode.currentIndexChanged.connect(
            lambda i: setattr(self.canvas, "erase", i == 1)
        )
        tools.addWidget(QLabel("Modo"), 0, 2)
        tools.addWidget(self.mode, 0, 3)
        tools.addWidget(QLabel("Tamaño del pincel"), 1, 0)
        self.size = QSlider(Qt.Orientation.Horizontal)
        self.size.setRange(3, 160)
        self.size.setValue(28)
        self.size.valueChanged.connect(lambda value: setattr(self.canvas, "brush", value))
        tools.addWidget(self.size, 1, 1, 1, 2)
        undo = QPushButton("Deshacer")
        undo.setMinimumHeight(34)
        # La conexión debe resolver el canvas al pulsar; aquí todavía no se ha creado.
        # Acceder a self.canvas directamente durante la construcción impedía abrir
        # el editor y hacía que el botón principal pareciera no responder.
        undo.clicked.connect(lambda: self.canvas.undo())
        tools.addWidget(undo, 1, 3)
        tools.setColumnStretch(1, 1)
        tools.setColumnStretch(2, 1)
        layout.addLayout(tools)

        self.canvas = MaskCanvas(self.image_path)
        if initial_mask_path:
            initial_mask_path = Path(initial_mask_path)
            if initial_mask_path.is_file():
                try:
                    loaded_mask = Image.open(initial_mask_path).convert("L")
                    if loaded_mask.size == self.canvas.original.size:
                        self.canvas.mask = loaded_mask
                        self.canvas._draw = ImageDraw.Draw(self.canvas.mask)
                        self.tool.setCurrentIndex(1)
                        self.canvas.set_tool("brush")
                except (OSError, ValueError):
                    pass
        self.canvas.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.canvas.setMinimumSize(180, 130)
        layout.addWidget(self.canvas, 1)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        clear = QPushButton("Quitar selección")
        cancel = QPushButton("Cancelar")
        save = QPushButton("Guardar recorte de pelo")
        for button in (clear, cancel, save):
            button.setMinimumHeight(38)
        clear.setMinimumWidth(140)
        cancel.setMinimumWidth(120)
        save.setMinimumWidth(200)
        clear.clicked.connect(self.clear_selection)
        cancel.clicked.connect(self.reject)
        save.clicked.connect(self.save)
        actions.addWidget(clear)
        actions.addStretch(1)
        actions.addWidget(cancel)
        actions.addWidget(save)
        layout.addLayout(actions)
        center_dialog_on_parent(self, parent)

    def clear_selection(self):
        self.canvas._snapshot()
        self.canvas.mask = Image.new("L", self.canvas.original.size, 0)
        self.canvas._draw = ImageDraw.Draw(self.canvas.mask)
        self.canvas.selection = None
        self.canvas.update()

    def save(self):
        if self.canvas.tool == "rectangle":
            selection = self.canvas.selection
            if selection is None:
                QMessageBox.warning(
                    self, "Falta seleccionar la zona",
                    "Arrastra sobre la fotografía para dibujar el recuadro que contiene el pelo."
                )
                return
            x1, y1, x2, y2 = selection
            if x2 - x1 < 4 or y2 - y1 < 4:
                QMessageBox.warning(self, "Recuadro demasiado pequeño",
                                    "Dibuja un recuadro algo más grande alrededor del pelo.")
                return
            self.canvas.mask = Image.new("L", self.canvas.original.size, 0)
            ImageDraw.Draw(self.canvas.mask).rectangle((x1, y1, x2, y2), fill=255)
        bbox = self.canvas.mask.getbbox()
        if not bbox:
            QMessageBox.warning(self, "Selección vacía", "Selecciona primero la zona del cabello.")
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
