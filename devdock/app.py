from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from devdock.data.projects import ProjectStore
from devdock.ui.main_window import MainWindow


def run() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("DevDock")
    app.setOrganizationName("DevDock")
    store = ProjectStore()
    store.initialize()
    window = MainWindow(store)
    window.show()
    return app.exec()
