from __future__ import annotations

from PySide6.QtWidgets import QApplication, QWidget


def fit_and_center_window(window: QWidget, preferred_width: int | None = None,
                          preferred_height: int | None = None) -> None:
    """Resize and center a window inside the available screen work area."""
    app = QApplication.instance()
    if app is None:
        return
    screen = window.screen() or app.primaryScreen()
    if screen is None:
        return
    area = screen.availableGeometry()
    width = preferred_width or window.width()
    height = preferred_height or window.height()
    window.setMinimumSize(min(window.minimumWidth(), area.width()), min(window.minimumHeight(), area.height()))
    window.setMaximumSize(area.size())
    width = min(max(window.minimumWidth(), width), area.width())
    height = min(max(window.minimumHeight(), height), area.height())
    window.resize(width, height)
    frame = window.frameGeometry()
    frame.moveCenter(area.center())
    window.move(frame.topLeft())


def center_dialog_on_parent(dialog: QWidget, parent: QWidget | None = None) -> None:
    app = QApplication.instance()
    screen = (parent.screen() if parent else None) or dialog.screen() or (app.primaryScreen() if app else None)
    if screen is None:
        return
    area = screen.availableGeometry()
    dialog.setMinimumSize(min(dialog.minimumWidth(), area.width()), min(dialog.minimumHeight(), area.height()))
    dialog.setMaximumSize(area.size())
    width = min(dialog.width(), area.width())
    height = min(dialog.height(), area.height())
    dialog.resize(width, height)
    if parent is not None:
        target = parent.frameGeometry().center()
    else:
        target = area.center()
    x = max(area.left(), min(target.x() - width // 2, area.right() - width + 1))
    y = max(area.top(), min(target.y() - height // 2, area.bottom() - height + 1))
    dialog.move(x, y)
