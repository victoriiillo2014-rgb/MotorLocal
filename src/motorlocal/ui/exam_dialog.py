from __future__ import annotations

from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QPushButton, QTextEdit

from motorlocal.core.hair_exam import LocalExamError, run_local_hair_exam
from motorlocal.ui.window_utils import center_dialog_on_parent


class ExamWorker(QThread):
    result_ready = Signal(str)
    error_ready = Signal(str)

    def __init__(self, analysis_path: str, references: list[dict], parent=None, display_path=None):
        super().__init__(parent)
        self.analysis_path = analysis_path
        self.display_path = display_path or analysis_path
        self.references = references

    def run(self):
        try:
            self.result_ready.emit(run_local_hair_exam(self.analysis_path, self.references))
        except LocalExamError as exc:
            self.error_ready.emit(str(exc))
        except Exception as exc:
            self.error_ready.emit("Error inesperado durante el examen local: " + str(exc))


class ExamResultDialog(QDialog):
    def __init__(self, image_path: str, result: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("MotorLocal · Resultado del examen local")
        self.resize(720, 600)
        layout = QVBoxLayout(self)
        title = QLabel("Resultado del examen")
        title.setStyleSheet("font-size: 18px; font-weight: bold;")
        layout.addWidget(title)
        layout.addWidget(QLabel(
            "Resultado conservador basado exclusivamente en recortes de cabello clasificados."
        ))

        image_label = QLabel()
        image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pixmap = QPixmap(image_path)
        if not pixmap.isNull():
            image_label.setPixmap(pixmap.scaled(
                240, 240, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            ))
        layout.addWidget(image_label)

        self.result = QTextEdit()
        self.result.setReadOnly(True)
        self.result.setPlainText(result)
        layout.addWidget(self.result, 1)
        close = QPushButton("Cerrar")
        close.clicked.connect(self.accept)
        layout.addWidget(close)
        center_dialog_on_parent(self, parent)
