import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PySide6.QtWidgets import QApplication, QPushButton

from motorlocal.modules.pelo.mask_editor import HairMaskEditor


def test_hair_mask_editor_opens_and_controls_fit(tmp_path):
    app = QApplication.instance() or QApplication([])
    image_path = tmp_path / "portrait.png"
    Image.new("RGB", (800, 1000), "white").save(image_path)

    dialog = HairMaskEditor(image_path, tmp_path / "Datos", "test-image")
    try:
        # Construir el diálogo no debe fallar y todos los botones principales
        # deben existir dentro de la ventana desde su apertura.
        buttons = {
            button.text(): button
            for button in dialog.findChildren(QPushButton)
        }
        assert "Deshacer" in buttons
        assert "Quitar selección" in buttons
        assert "Cancelar" in buttons
        assert "Guardar recorte de pelo" in buttons

        buttons["Deshacer"].click()
        dialog.show()
        app.processEvents()
        for label in ("Quitar selección", "Cancelar", "Guardar recorte de pelo"):
            button = buttons[label]
            top_left = dialog.mapFromGlobal(button.mapToGlobal(button.rect().topLeft()))
            assert dialog.rect().contains(top_left)
    finally:
        dialog.close()
        dialog.deleteLater()
        app.processEvents()
