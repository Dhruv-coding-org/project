"""Entry point for WinPulse Cleaner desktop application."""

from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path


def main() -> int:
    app_dir = os.path.dirname(os.path.abspath(__file__))
    if app_dir not in sys.path:
        sys.path.insert(0, app_dir)
    os.chdir(app_dir)

    try:
        import ctypes
        if os.name == "nt":
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("WinPulse.Cleaner.Desktop.1")

        from PySide6.QtWidgets import QApplication
        from ui.main_window import WinPulseMainWindow

        icon_path = os.path.join(app_dir, "assets", "winpulse.ico")
        app = QApplication(sys.argv)
        app.setApplicationName("WinPulse Cleaner")
        window = WinPulseMainWindow(icon_path=icon_path)
        window.show()
        window.raise_()
        window.activateWindow()
        return app.exec()
    except Exception:
        log_dir = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "WinPulseCleaner"
        log_dir.mkdir(parents=True, exist_ok=True)
        (log_dir / "crash.log").write_text(traceback.format_exc(), encoding="utf-8")
        raise


if __name__ == "__main__":
    sys.exit(main())
