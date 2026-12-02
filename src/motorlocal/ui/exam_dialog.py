from __future__ import annotations

import json
from pathlib import Path

import keyring
from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QDialogButtonBox, QMessageBox, QTextEdit, QScrollArea, QWidget
)

from motorlocal.core.vision_exam import DEFAULT_MODEL, VisionExamError, analyze_hair_image


KEYRING_SERVICE = "MotorLocal"
KEYRING_USERNAME = "openai_api_key"


def open_ai_api_key() -> str | None:
    try:
        return keyring.get_password(KEYRING_SERVICE, KEYRING_USERNAME)
    except Exception:
        return None


class VisionSettingsDialog(QDialog):
    """Configuración del proveedor de visión; la clave se guarda en el almacén del sistema."""

    def __init__(self, data_root: Path, parent=None):
        super().__init__(parent)
        self.data_root = Path(data_root)
        self.config_path = self.data_root / "Configuracion" / "examen_vision.json"
        self.setWindowTitle("MotorLocal · Configurar Examen")
        self.setMinimumWidth(520)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            "El examen usa OpenAI API para analizar la fotografía. "
            "La API requiere una clave y facturación propia; no está incluida "
            "en una suscripción de ChatGPT."
        ))
        layout.addWidget(QLabel("Clave API (se guarda en el almacén seguro de Windows):"))
        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_edit.setPlaceholderText("sk-… (se deja vacío para conservar la clave actual)")
        layout.addWidget(self.key_edit)

        layout.addWidget(QLabel("Modelo de visión:"))
        self.model_edit = QLineEdit(DEFAULT_MODEL)
        layout.addWidget(self.model_edit)
        self.status = QLabel("Clave guardada" if open_ai_api_key() else "Todavía no hay una clave configurada")
        layout.addWidget(self.status)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        remove = QPushButton("Eliminar clave guardada")
        remove.clicked.connect(self.remove_key)
        layout.addWidget(remove)

        if self.config_path.exists():
            try:
                config = json.loads(self.config_path.read_text(encoding="utf-8"))
                self.model_edit.setText(config.get("model", DEFAULT_MODEL))
            except (OSError, json.JSONDecodeError):
                pass

    def save(self):
        new_key = self.key_edit.text().strip()
        if new_key:
            try:
                keyring.set_password(KEYRING_SERVICE, KEYRING_USERNAME, new_key)
            except Exception as exc:
                QMessageBox.critical(
                    self, "No se pudo guardar la clave",
                    "Windows no permitió guardar la clave en su almacén seguro.\n" + str(exc)
                )
                return
        if not open_ai_api_key():
            QMessageBox.warning(self, "Falta la clave API", "Introduce una clave de OpenAI API para poder analizar imágenes.")
            return
        model = self.model_edit.text().strip() or DEFAULT_MODEL
        try:
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            self.config_path.write_text(
                json.dumps({"model": model}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError as exc:
            QMessageBox.critical(self, "Error de configuración", str(exc))
            return
        self.accept()

    def remove_key(self):
        answer = QMessageBox.question(
            self, "Eliminar clave",
            "¿Eliminar la clave API de MotorLocal del almacén seguro de Windows?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            keyring.delete_password(KEYRING_SERVICE, KEYRING_USERNAME)
            self.status.setText("Clave eliminada")
        except keyring.errors.PasswordDeleteError:
            self.status.setText("No había una clave guardada")
        except Exception as exc:
            QMessageBox.critical(self, "No se pudo eliminar", str(exc))


class ExamWorker(QThread):
    result_ready = Signal(str)
    error_ready = Signal(str)

    def __init__(self, image_path: str, api_key: str, model: str, parent=None):
        super().__init__(parent)
        self.image_path = image_path
        self.api_key = api_key
        self.model = model

    def run(self):
        try:
            result = analyze_hair_image(self.image_path, self.api_key, self.model)
            self.result_ready.emit(result)
        except VisionExamError as exc:
            self.error_ready.emit(str(exc))
        except Exception as exc:
            self.error_ready.emit("Error inesperado durante el examen: " + str(exc))


class ExamResultDialog(QDialog):
    def __init__(self, image_path: str, result: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("MotorLocal · Resultado del Examen")
        self.resize(760, 650)
        layout = QVBoxLayout(self)
        title = QLabel("Análisis del cabello")
        title.setStyleSheet("font-size: 18px; font-weight: bold;")
        layout.addWidget(title)
        layout.addWidget(QLabel(
            "Modo a ciegas: se analizó únicamente la fotografía seleccionada. "
            "MotorLocal no buscó la imagen ni consultó sus fichas guardadas."
        ))

        image_label = QLabel()
        image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pixmap = QPixmap(image_path)
        if not pixmap.isNull():
            image_label.setPixmap(pixmap.scaled(
                260, 260, Qt.AspectRatioMode.KeepAspectRatio,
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
