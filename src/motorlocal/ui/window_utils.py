from __future__ import annotations

from PySide6.QtWidgets import QApplication, QWidget


def _available_area(window: QWidget):
    app = QApplication.instance()
    if app is None:
        return None
    screen = window.screen() or app.primaryScreen()
    return screen.availableGeometry() if screen else None


def fit_and_center_window(window: QWidget, preferred_width: int | None = None,
                          preferred_height: int | None = None) -> None:
    """Fit a top-level window to the usable screen area, including small displays."""
    area = _available_area(window)
    if area is None:
        return
    width = min(preferred_width or window.width(), area.width())
    height = min(preferred_height or window.height(), area.height())
    window.setMinimumSize(min(window.minimumWidth(), width), min(window.minimumHeight(), height))
    window.setMaximumSize(area.size())
    window.resize(width, height)
    frame = window.frameGeometry()
    frame.moveCenter(area.center())
    window.move(frame.topLeft())


def center_dialog_on_parent(dialog: QWidget, parent: QWidget | None = None) -> None:
    """Never impose a minimum larger than the available work area."""
    app = QApplication.instance()
    screen = (parent.screen() if parent else None) or dialog.screen() or (app.primaryScreen() if app else None)
    if screen is None:
        return
    area = screen.availableGeometry()
    width = min(dialog.width() or 900, area.width())
    height = min(dialog.height() or 650, area.height())
    dialog.setMinimumSize(min(dialog.minimumWidth(), width), min(dialog.minimumHeight(), height))
    dialog.setMaximumSize(area.size())
    dialog.resize(width, height)
    target = parent.frameGeometry().center() if parent is not None else area.center()
    x = max(area.left(), min(target.x() - width // 2, area.right() - width + 1))
    y = max(area.top(), min(target.y() - height // 2, area.bottom() - height + 1))
    dialog.move(x, y)
