import sys
from PySide6.QtWidgets import QApplication
from motorlocal.ui.main_window import MainWindow
def main():
 app=QApplication(sys.argv); app.setApplicationName("MotorLocal"); w=MainWindow(); w.show(); return app.exec()
