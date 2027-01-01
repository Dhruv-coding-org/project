"""Entry point for WinPulse Cleaner desktop application."""

from __future__ import annotations

import os
import sys

from PySide6.QtWidgets import QApplication

from ui.main_window import WinPulseMainWindow


def main() -> int:
    app_dir = os.path.dirname(os.path.abspath(__file__))
    icon_path = os.path.join(app_dir, "assets", "winpulse.ico")

    app = QApplication(sys.argv)
    app.setApplicationName("WinPulse Cleaner")
    window = WinPulseMainWindow(icon_path=icon_path)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
