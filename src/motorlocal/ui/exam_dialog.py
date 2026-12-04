from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QHeaderView,
    QHBoxLayout, QLabel, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget, QApplication, QScrollArea,
    QPushButton,
)

from motorlocal.ui.window_utils import center_dialog_on_parent
from motorlocal.core.hair_exam import run_local_hair_exam
from motorlocal.core.catalog_loader import load_catalog
from motorlocal.core.hair_rules import FALL_LOCATION_OPTIONS, FIELDS, PARENT_OPTIONS, normalize_attributes, is_field_applicable, filtered_options


class ExamWorker(QThread):
    """Ejecuta el examen visual fuera del hilo de la interfaz."""

    result_ready = Signal(str)
    error_ready = Signal(str)

    def __init__(
        self,
        image_path: str,
        references: list[dict],
        parent=None,
        display_path: str | None = None,
        face_image_path: str | None = None,
    ):
        super().__init__(parent)
        self.image_path = image_path
        self.references = references
        self.display_path = display_path or image_path
        self.face_image_path = face_image_path
        self.exam_id = ""
        self.crop_path = image_path

    def run(self):
        try:
            result = run_local_hair_exam(
                self.image_path, self.references, face_image_path=self.face_image_path
            )
        except Exception as exc:
            self.error_ready.emit(str(exc))
        else:
            self.result_ready.emit(result)


def split_predicted_values(value: str) -> list[str]:
    """Separa valores múltiples solo ante delimitadores habituales explícitos."""
    parts = re.split(r"\s*;\s*|\s+\+\s+|,\s*|\s+y\s+", value, flags=re.IGNORECASE)
    return [part.strip() for part in parts if part.strip()]


STATUS_LABELS = {
    "Pendiente": None,
    "Correcto": "correct",
    "Parcialmente correcto": "partial",
    "Incorrecto": "wrong",
    "No identificado": "unknown",
}

CATALOG_FILES = {
    "Color": "colores.json",
    "Tono fantasía": "tonos_fantasia.json",
    "Tonos de las mechas": "colores_mechas.json",
    "Color predominante": "colores_predominantes.json",
    "Longitud": "longitudes.json",
    "Textura": "texturas.json",
    "Tipo de flequillo": "flequillos.json",
    "Peinado": "peinados.json",
    "Corte": "cortes.json",
    "Recogido": "recogidos.json",
    "Coleta": "coletas.json",
    "Trenza": "trenzas.json",
    "Moño": "monos.json",
    "Tipo de capas y degradados": "capas_y_degradados.json",
    "Partición": "particiones.json",
    "Peluca o extensión": "pelucas_y_extensiones.json",
    "Tipo de accesorio": "accesorios.json",
}




def _side_value_matches(predicted: str, option: str) -> bool:
    """Comprueba si la predicción ya contiene una de las opciones de lado."""
    return predicted.strip().casefold() == option.casefold()


def _keep_one_side_choice(group, current, checked: bool):
    """Las opciones de disposición y lado son excluyentes dentro de cada grupo."""
    if checked:
        for _label, other in group:
            if other is not current and other.isChecked():
                other.blockSignals(True)
                other.setChecked(False)
                other.blockSignals(False)

class ExamResultDialog(QDialog):
    def __init__(
        self, image_path: str, result: str, parent=None,
        exam_id: str = "", crop_path: str = "", source_sha256: str | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("MotorLocal · Resultado y aprendizaje del examen")
        screen = (parent.screen() if parent else None) or QApplication.primaryScreen()
        available = screen.availableGeometry() if screen else None
        width = min(1180, available.width()) if available else 1100
        height = min(760, available.height()) if available else 700
        self.resize(width, height)
        self.setMinimumSize(min(380, width), min(300, height))
        self.exam_id = exam_id
        self.crop_path = crop_path
        self.source_sha256 = source_sha256
        self.feedback_entries = []
        self.reference_id = ""
        layout = QVBoxLayout(self)
        title = QLabel("Resultado del examen de Pelo")
        title.setStyleSheet("font-size: 18px; font-weight: bold;")
        layout.addWidget(title)
        instruction = QLabel(
            "Revisa cada característica. Si el resultado es parcial o incorrecto, "
            "selecciona el valor correcto en el desplegable correspondiente. "
            "También puedes conservar los valores acertados marcando sus casillas."
        )
        instruction.setWordWrap(True)
        layout.addWidget(instruction)

        # Acciones rápidas para evaluar todos los campos de una vez.
        # Después se puede ajustar cualquier característica individualmente.
        quick_actions = QHBoxLayout()
        quick_actions.addWidget(QLabel("Evaluación rápida:"))
        all_wrong_button = QPushButton("Todo incorrecto")
        all_wrong_button.setObjectName("exam_all_incorrect")
        all_correct_button = QPushButton("Todo correcto")
        all_correct_button.setObjectName("exam_all_correct")
        all_wrong_button.setToolTip(
            "Marca todos los campos como incorrectos; después puedes corregir los acertados."
        )
        all_correct_button.setToolTip(
            "Marca todos los campos como correctos; después puedes cambiar los que no lo sean."
        )
        all_wrong_button.clicked.connect(lambda: self._set_all_status("Incorrecto"))
        all_correct_button.clicked.connect(lambda: self._set_all_status("Correcto"))
        quick_actions.addWidget(all_wrong_button)
        quick_actions.addWidget(all_correct_button)
        quick_actions.addStretch(1)
        layout.addLayout(quick_actions)

        crop_caption = QLabel(
            "Recorte de pelo analizado · esta es la referencia que se compara y se guarda para aprender"
        )
        crop_caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        crop_caption.setWordWrap(True)
        layout.addWidget(crop_caption)
        image_label = QLabel()
        image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pixmap = QPixmap(image_path)
        if not pixmap.isNull():
            image_label.setPixmap(pixmap.scaled(
                100, 100, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            ))
        layout.addWidget(image_label, 0, Qt.AlignmentFlag.AlignHCenter)
        image_label.setMaximumHeight(105)

        anatomy_lines = []
        in_anatomy = False
        for line in result.splitlines():
            if line.startswith("REFERENCIAS ANATÓMICAS ·"):
                in_anatomy = True
                continue
            if in_anatomy and line.strip():
                anatomy_lines.append(line.strip())
        if anatomy_lines:
            anatomy_label = QLabel(
                "Análisis facial de apoyo (fotografía original):\\n"
                + "\\n".join(anatomy_lines)
            )
            anatomy_label.setWordWrap(True)
            anatomy_label.setStyleSheet(
                "padding: 6px; background: palette(alternate-base); border-radius: 4px;"
            )
            layout.addWidget(anatomy_label)

        parsed = {}
        for line in result.splitlines():
            if line.startswith("ID_REFERENCIA:"):
                self.reference_id = line.partition(":")[2].strip()
            if line.startswith("• ") and ":" in line:
                field, value = line[2:].split(":", 1)
                parsed[field.strip()] = value.strip()
        parsed = normalize_attributes(parsed)

        self.table = QTableWidget(len(FIELDS), 5, self)
        self.table.setHorizontalHeaderLabels([
            "Característica", "Resultado del motor", "Evaluación",
            "Valores acertados", "Corrección / valor correcto",
        ])
        self.table.verticalHeader().setVisible(False)
        self.table.setWordWrap(True)
        self.table.setAlternatingRowColors(True)
        self.table.setMinimumHeight(180)
        self.table.setMinimumWidth(0)
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.table.setSizeAdjustPolicy(QTableWidget.SizeAdjustPolicy.AdjustToContents)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        for column, width_hint in enumerate((125, 180, 145, 210, 250)):
            self.table.setColumnWidth(column, width_hint)
        self.table.setMinimumWidth(910)

        self.status_boxes = {}
        self.correction_boxes = {}
        self.value_checks = {}
        catalog_dir = Path(__file__).resolve().parents[1] / "modules" / "pelo" / "catalogs"
        catalogs = {}
        for field_name, filename in CATALOG_FILES.items():
            try:
                catalog = load_catalog(catalog_dir / filename)
                options = [item["label"] for item in catalog["items"]]
                catalogs[field_name] = filtered_options(field_name, options, {})
                if field_name == "Peinado":
                    catalogs[field_name].extend(["Coleta", "Trenza", "Moño"])
            except Exception:
                catalogs[field_name] = []
        catalogs.update(PARENT_OPTIONS)
        # La dirección de caída es un único dato, independiente de la raya.
        catalogs["Ubicación exacta de la caída"] = list(FALL_LOCATION_OPTIONS)
        catalogs["Dirección de la caída"] = [
            "Hacia la izquierda de la imagen",
            "Hacia la derecha de la imagen",
            "Hacia ambos lados",
            "Hacia atrás (por detrás)",
            "Hacia delante (tapando parte del rostro)",
        ]
        volume_catalog = load_catalog(catalog_dir / "volumen_y_acabados.json")
        volume_labels = [item["label"] for item in volume_catalog["items"]]
        catalogs["Volumen"] = [v for v in volume_labels if v in {"Bajo", "Medio", "Alto", "Muy alto"}]
        catalogs["Acabado"] = [v for v in volume_labels if v not in {"Bajo", "Medio", "Alto", "Muy alto"}]
        for row, field in enumerate(FIELDS):
            predicted = parsed.get(field, "No identificado")
            self.table.setItem(row, 0, QTableWidgetItem(field))
            self.table.setItem(row, 1, QTableWidgetItem(predicted))

            status = QComboBox()
            status.addItems(list(STATUS_LABELS))
            # "Pendiente" es el valor inicial: no se registra como feedback
            # hasta que la persona elija expresamente un veredicto.
            self.status_boxes[field] = status
            self.table.setCellWidget(row, 2, status)

            values_cell = QWidget()
            values_layout = QVBoxLayout(values_cell)
            values_layout.setContentsMargins(4, 2, 4, 2)
            values_layout.setSpacing(1)
            tokens = split_predicted_values(predicted)
            checks = []
            side_choices = (
                catalogs["Dirección de la caída"]
                if field == "Dirección de la caída" else []
            )
            if side_choices:
                # Estas casillas aparecen aunque Google no haya podido determinar
                # el lado, para que la persona pueda completar el dato manualmente.
                for token in side_choices:
                    check = QCheckBox(token)
                    check.setChecked(_side_value_matches(predicted, token))
                    checks.append((token, check))
                    values_layout.addWidget(check)
                for token, check in checks:
                    check.toggled.connect(
                        lambda checked, current=check, group=checks:
                        _keep_one_side_choice(group, current, checked)
                    )
                    check.toggled.connect(
                        lambda checked, value=token, field_name=field:
                        self._side_choice_changed(field_name, value, checked)
                    )
                values_layout.addStretch(1)
            elif tokens and predicted.casefold() not in {
                "no identificado", "no especificado", "no especificada"
            }:
                for token in tokens:
                    check = QCheckBox(token)
                    check.setChecked(True)
                    checks.append((token, check))
                    values_layout.addWidget(check)
                values_layout.addStretch(1)
            else:
                values_layout.addWidget(QLabel("—"))
            self.value_checks[field] = checks
            self.table.setCellWidget(row, 3, values_cell)

            correction = QComboBox()
            correction.setMinimumWidth(180)
            if field in {"Dirección de la caída", "Ubicación exacta de la caída", "Tonos de las mechas"}:
                correction.setEditable(True)
                correction.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
                correction.setPlaceholderText("Escribe varios tonos si hace falta" if field == "Tonos de las mechas" else "Escribe el dato exacto")
            correction.addItem("— Selecciona el valor correcto —", "")
            correction.addItems(catalogs.get(field, []))
            # El selector está disponible desde que aparece el resultado.
            # Elegir una corrección marca automáticamente el campo como
            # incorrecto, sin tener que cambiar primero otro desplegable.
            self.correction_boxes[field] = correction
            self.table.setCellWidget(row, 4, correction)
            # Dos líneas ya no compiten por una fila de 48 px: las casillas
            # y el campo de texto ocupan columnas independientes.
            self.table.setRowHeight(
                row, 142 if field == "Dirección de la caída" else 58
            )

            def update_checks(label, field_name=field):
                for _, check in self.value_checks[field_name]:
                    # La dirección de caída se puede elegir directamente, incluso
                    # cuando la evaluación todavía está en «Pendiente».
                    # La selección manual cambiará después el estado a Incorrecto.
                    if field_name == "Dirección de la caída":
                        check.setEnabled(True)
                    else:
                        check.setEnabled(label in {"Correcto", "Parcialmente correcto", "Incorrecto"})
                    if field_name != "Dirección de la caída":
                        if label == "Incorrecto":
                            check.setChecked(False)
                        elif label == "Correcto":
                            check.setChecked(True)
                # El selector permanece disponible en todo momento.
                if label == "Correcto":
                    self.correction_boxes[field_name].setCurrentIndex(0)
            status.currentTextChanged.connect(update_checks)

            def correction_selected(index, field_name=field):
                if (
                    index > 0
                    and self.status_boxes[field_name].currentText() == "Pendiente"
                ):
                    self.status_boxes[field_name].setCurrentText("Incorrecto")

            correction.currentIndexChanged.connect(correction_selected)

        def update_dependent_rows(*_args):
            effective = {}
            for field_name in FIELDS:
                predicted_value = parsed.get(field_name, "No identificado")
                correction_box = self.correction_boxes[field_name]
                effective[field_name] = (
                    correction_box.currentText()
                    if correction_box.currentIndex() > 0 else predicted_value
                )
            for row_index, field_name in enumerate(FIELDS):
                self.table.setRowHidden(
                    row_index, not is_field_applicable(field_name, effective)
                )

        for field_name, correction_box in self.correction_boxes.items():
            if field_name in PARENT_OPTIONS or field_name in {"Peinado", "Color", "Tono fantasía", "Tonos de las mechas"}:
                correction_box.currentIndexChanged.connect(update_dependent_rows)
        update_dependent_rows()

        # La tabla conserva columnas legibles y activa su propia barra horizontal
        # en pantallas estrechas; la ventana completa sigue pudiendo reducirse.
        table_scroll = QScrollArea(self)
        table_scroll.setWidgetResizable(True)
        table_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        table_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        table_scroll.setWidget(self.table)
        layout.addWidget(table_scroll, 1)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText(
            "Confirmar y guardar correcciones"
        )
        buttons.accepted.connect(self._collect_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        center_dialog_on_parent(self, parent)
        # El resultado del examen se abre maximizado para que no se oculten columnas.
        self.setWindowState(self.windowState() | Qt.WindowState.WindowMaximized)

    def _side_choice_changed(self, field_name: str, value: str, checked: bool):
        """Guarda la elección manual de caída como corrección del examen."""
        if checked:
            self.correction_boxes[field_name].setCurrentText(value)
            self.status_boxes[field_name].setCurrentText("Incorrecto")

    def _set_all_status(self, label: str):
        """Aplica un veredicto a todos los campos; cada uno sigue siendo editable."""
        if label not in {"Correcto", "Incorrecto"}:
            return
        for status in self.status_boxes.values():
            status.setCurrentText(label)

    def _collect_and_accept(self):
        entries = []
        for field in FIELDS:
            if self.table.isRowHidden(FIELDS.index(field)):
                continue
            label = self.status_boxes[field].currentText()
            verdict = STATUS_LABELS[label]
            if verdict is None:
                continue
            predicted = self.table.item(FIELDS.index(field), 1).text()
            accepted = [
                token for token, check in self.value_checks[field]
                if check.isChecked()
            ]
            corrected = self.correction_boxes[field].currentData() or ""
            if not corrected:
                corrected = self.correction_boxes[field].currentText()
                if corrected.startswith("—"):
                    corrected = ""
            if verdict == "correct" and not corrected:
                corrected = predicted
            if verdict == "unknown":
                accepted = []
                corrected = ""
            entries.append({
                "field_name": field,
                "predicted_value": predicted,
                "accepted_values": accepted,
                "corrected_value": corrected,
                "verdict": verdict,
                "reference_id": self.reference_id or None,
            })
        self.feedback_entries = entries
        self.accept()
