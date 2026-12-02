import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QPushButton

from motorlocal.ui.exam_dialog import ExamResultDialog


def test_exam_bulk_evaluation_can_be_overridden_per_field():
    app = QApplication.instance() or QApplication([])
    dialog = ExamResultDialog(
        "missing-image.png",
        "EXAMEN LOCAL · RESULTADO CONSERVADOR\n• Color: Castaño\n• Textura: Ondulado",
    )
    try:
        wrong = dialog.findChild(QPushButton, "exam_all_incorrect")
        correct = dialog.findChild(QPushButton, "exam_all_correct")
        assert wrong is not None
        assert correct is not None

        wrong.click()
        assert all(
            box.currentText() == "Incorrecto"
            for box in dialog.status_boxes.values()
        )

        # La evaluación masiva no bloquea la corrección individual posterior.
        dialog.status_boxes["Color"].setCurrentText("Correcto")
        assert dialog.status_boxes["Color"].currentText() == "Correcto"
        assert dialog.status_boxes["Textura"].currentText() == "Incorrecto"

        correct.click()
        assert all(
            box.currentText() == "Correcto"
            for box in dialog.status_boxes.values()
        )
    finally:
        dialog.close()
        dialog.deleteLater()
        app.processEvents()
