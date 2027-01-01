"""Entry point for WinPulse Cleaner desktop application."""

from __future__ import annotations

import ctypes
import os
import sys
import traceback
from pathlib import Path


def _apply_win32_window_icon(hwnd: int, ico_path: str) -> None:
    """Explicitly set WM_SETICON (small & big) on the native HWND so Windows 11 taskbar displays our icon."""
    if os.name != "nt" or not os.path.exists(ico_path):
        return
    try:
        IMAGE_ICON = 1
        LR_LOADFROMFILE = 0x0010
        WM_SETICON = 0x0080
        ICON_SMALL = 0
        ICON_BIG = 1
        user32 = ctypes.windll.user32
        h_small = user32.LoadImageW(None, ico_path, IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
        h_big = user32.LoadImageW(None, ico_path, IMAGE_ICON, 48, 48, LR_LOADFROMFILE)
        if h_small:
            user32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, h_small)
        if h_big:
            user32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, h_big)
    except Exception:
        pass


def main() -> int:
    app_dir = os.path.dirname(os.path.abspath(__file__))
    if app_dir not in sys.path:
        sys.path.insert(0, app_dir)
    os.chdir(app_dir)

    try:
        # Must be set BEFORE QApplication is created so Windows groups and icons our taskbar button properly
        if os.name == "nt":
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("WinPulse.Cleaner.Desktop.1")

        from PySide6.QtGui import QIcon
        from PySide6.QtWidgets import QApplication
        from ui.main_window import WinPulseMainWindow

        icon_path = os.path.join(app_dir, "assets", "winpulse.ico")
        app = QApplication(sys.argv)
        app.setApplicationName("WinPulse Cleaner")
        app.setApplicationDisplayName("WinPulse Cleaner")
        if os.path.exists(icon_path):
            app.setWindowIcon(QIcon(icon_path))

        window = WinPulseMainWindow(icon_path=icon_path)
        window.show()
        _apply_win32_window_icon(int(window.winId()), icon_path)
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
