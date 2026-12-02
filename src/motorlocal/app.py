import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from motorlocal.ui.main_window import MainWindow


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("MotorLocal")
    icon_path = Path(__file__).resolve().parent / "assets" / "motorlocal.ico"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
