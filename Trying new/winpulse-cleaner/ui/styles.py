"""Adaptive Light/Dark design-system stylesheet for WinPulse Cleaner (design.md palette + curved centered buttons)."""

from __future__ import annotations

import os


def detect_system_is_dark() -> bool:
    """Detect current Windows Light/Dark app theme from the registry (defaults to False on error)."""
    if os.name == "nt":
        try:
            import winreg

            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            ) as key:
                value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
                return int(value) == 0
        except Exception:
            pass
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QGuiApplication

        app = QGuiApplication.instance()
        if app is not None:
            return app.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except Exception:
        pass
    return False


def resolve_is_dark(theme_mode: str) -> bool:
    """Resolve 'system' | 'dark' | 'light' into a concrete boolean."""
    mode = (theme_mode or "system").lower()
    if mode == "dark":
        return True
    if mode == "light":
        return False
    return detect_system_is_dark()


LIGHT_PALETTE = {
    "bg": "#F9F8F5",
    "surface": "#FFFFFF",
    "surface_alt": "#FAF9F6",
    "surface_header": "#F4F1EB",
    "surface_hover": "#F1EDE6",
    "border": "#E5E0D8",
    "border_strong": "#D5CFC4",
    "text": "#1E1E1C",
    "text_soft": "#4A4742",
    "muted": "#6E6A63",
    "accent": "#B84A28",
    "accent_hover": "#9E3D1F",
    "accent_border": "#9E3D1F",
    "accent_tint": "#FBF1EE",
    "accent_tint_border": "#E8C5BA",
    "danger": "#A62B21",
    "danger_hover": "#8A2219",
    "danger_tint": "#FDF2F2",
    "danger_tint_border": "#E5B9B5",
    "success": "#1E6B45",
    "success_bg": "#F2F8F4",
    "success_border": "#C5DFCE",
    "warn": "#9A5B13",
    "warn_bg": "#FEF8EE",
    "warn_border": "#EED6A8",
    "disabled_bg": "#EAE6DF",
    "disabled_text": "#9A958C",
    "disabled_border": "#DCD6CC",
    "gridline": "#EFECE6",
    "bar_bg": "#EFECE6",
    "scroll_track": "#F4F1EB",
    "scroll_handle": "#CFC9BE",
    "scroll_hover": "#ABA497",
    "on_accent": "#FFFFFF",
}

DARK_PALETTE = {
    "bg": "#141413",
    "surface": "#1E1E1C",
    "surface_alt": "#191917",
    "surface_header": "#252422",
    "surface_hover": "#2A2926",
    "border": "#31302C",
    "border_strong": "#42403B",
    "text": "#F2EFE9",
    "text_soft": "#C9C4BA",
    "muted": "#9E9990",
    "accent": "#D46542",
    "accent_hover": "#BE5534",
    "accent_border": "#E07B5B",
    "accent_tint": "#2E1F1A",
    "accent_tint_border": "#5A3327",
    "danger": "#C9443A",
    "danger_hover": "#AD362D",
    "danger_tint": "#2E1A19",
    "danger_tint_border": "#5C2B27",
    "success": "#4CA877",
    "success_bg": "#17261E",
    "success_border": "#2B4A38",
    "warn": "#E0A44D",
    "warn_bg": "#2B2214",
    "warn_border": "#544021",
    "disabled_bg": "#242320",
    "disabled_text": "#6B6760",
    "disabled_border": "#33312D",
    "gridline": "#282724",
    "bar_bg": "#282724",
    "scroll_track": "#1A1917",
    "scroll_handle": "#42403B",
    "scroll_hover": "#5A5750",
    "on_accent": "#FFFFFF",
}


def get_palette(theme_mode: str = "system") -> dict:
    """Return active color token dictionary for the resolved theme."""
    return DARK_PALETTE if resolve_is_dark(theme_mode) else LIGHT_PALETTE


def get_stylesheet(theme_mode: str = "system") -> str:
    """Build Qt stylesheet from design-system tokens with centered, curved pill buttons."""
    p = get_palette(theme_mode)
    return f"""
QMainWindow, QWidget {{
    background-color: {p['bg']};
    color: {p['text']};
    font-family: "Plus Jakarta Sans", "Segoe UI", sans-serif;
    font-size: 13px;
}}

QFrame#Sidebar {{
    background-color: {p['surface']};
    border-right: 1px solid {p['border']};
}}

QLabel#AppTitle {{
    font-size: 19px;
    font-weight: 700;
    color: {p['text']};
    padding: 4px 0px 0px 0px;
}}

QLabel#AppSubtitle {{
    font-size: 11px;
    color: {p['muted']};
}}

QLabel#PageTitle {{
    font-size: 21px;
    font-weight: 700;
    color: {p['text']};
}}

QLabel#MutedText {{
    color: {p['muted']};
    font-size: 12px;
}}

QLabel#BannerInfo {{
    background-color: {p['surface']};
    border: 1px solid {p['border_strong']};
    border-left: 3px solid {p['accent']};
    border-radius: 10px;
    padding: 10px 14px;
    color: {p['text']};
    font-weight: 500;
}}

QLabel#BannerSuccess {{
    background-color: {p['success_bg']};
    border: 1px solid {p['success_border']};
    border-left: 3px solid {p['success']};
    border-radius: 10px;
    padding: 10px 14px;
    color: {p['success']};
    font-weight: 500;
}}

QLabel#BannerWarn {{
    background-color: {p['warn_bg']};
    border: 1px solid {p['warn_border']};
    border-left: 3px solid {p['warn']};
    border-radius: 10px;
    padding: 10px 14px;
    color: {p['warn']};
    font-weight: 500;
}}

/* ---- Every button has centered text & curved pill edges ---- */
QPushButton {{
    text-align: center;
    border-radius: 18px;
    padding: 8px 18px;
    min-height: 20px;
    font-weight: 600;
}}

QPushButton#NavBtn {{
    text-align: center;
    padding: 9px 14px;
    min-height: 20px;
    border-radius: 18px;
    border: 1px solid transparent;
    background-color: transparent;
    color: {p['text_soft']};
    font-weight: 600;
}}

QPushButton#NavBtn:hover {{
    background-color: {p['surface_hover']};
    color: {p['text']};
}}

QPushButton#NavBtn:checked {{
    background-color: {p['accent_tint']};
    border: 1px solid {p['accent_tint_border']};
    color: {p['accent']};
    font-weight: 700;
}}

QPushButton#ThemeToggleBtn {{
    text-align: center;
    background-color: {p['surface_header']};
    color: {p['text']};
    border: 1px solid {p['border_strong']};
    border-radius: 18px;
    padding: 8px 14px;
    min-height: 20px;
    font-size: 12px;
    font-weight: 600;
}}

QPushButton#ThemeToggleBtn:hover {{
    background-color: {p['surface_hover']};
    border-color: {p['accent']};
    color: {p['accent']};
}}

QPushButton#PrimaryBtn {{
    text-align: center;
    background-color: {p['accent']};
    color: {p['on_accent']};
    border: 1px solid {p['accent_border']};
    border-radius: 18px;
    padding: 8px 20px;
    min-height: 20px;
    font-weight: 600;
}}

QPushButton#PrimaryBtn:hover {{
    background-color: {p['accent_hover']};
}}

QPushButton#PrimaryBtn:disabled {{
    background-color: {p['disabled_bg']};
    color: {p['disabled_text']};
    border-color: {p['disabled_border']};
}}

QPushButton#DangerBtn {{
    text-align: center;
    background-color: {p['danger']};
    color: {p['on_accent']};
    border: 1px solid {p['danger_hover']};
    border-radius: 18px;
    padding: 8px 20px;
    min-height: 20px;
    font-weight: 600;
}}

QPushButton#DangerBtn:hover {{
    background-color: {p['danger_hover']};
}}

QPushButton#DangerBtn:disabled {{
    background-color: {p['disabled_bg']};
    color: {p['disabled_text']};
    border-color: {p['disabled_border']};
}}

QPushButton#SecondaryBtn {{
    text-align: center;
    background-color: {p['surface']};
    color: {p['text']};
    border: 1px solid {p['border_strong']};
    border-radius: 18px;
    padding: 8px 18px;
    min-height: 20px;
    font-weight: 600;
}}

QPushButton#SecondaryBtn:hover {{
    background-color: {p['surface_hover']};
    border-color: {p['accent']};
}}

QPushButton#SecondaryBtn:disabled {{
    background-color: {p['disabled_bg']};
    color: {p['disabled_text']};
    border-color: {p['disabled_border']};
}}

QPushButton#RowDeleteBtn {{
    text-align: center;
    background-color: {p['danger_tint']};
    color: {p['danger']};
    border: 1px solid {p['danger_tint_border']};
    border-radius: 12px;
    padding: 3px 12px;
    min-height: 16px;
    font-size: 11px;
    font-weight: 600;
}}

QPushButton#RowDeleteBtn:hover {{
    background-color: {p['danger']};
    color: {p['on_accent']};
    border-color: {p['danger']};
}}

QFrame#Card {{
    background-color: {p['surface']};
    border: 1px solid {p['border']};
    border-radius: 12px;
}}

QTreeWidget, QTableWidget, QListWidget {{
    background-color: {p['surface']};
    border: 1px solid {p['border']};
    border-radius: 10px;
    alternate-background-color: {p['surface_alt']};
    selection-background-color: {p['accent_tint']};
    selection-color: {p['text']};
    color: {p['text']};
    gridline-color: {p['gridline']};
    outline: none;
}}

QTreeWidget::item, QTableWidget::item {{
    padding: 4px 6px;
}}

QHeaderView::section {{
    background-color: {p['surface_header']};
    color: {p['text_soft']};
    padding: 7px 8px;
    border: none;
    border-bottom: 1px solid {p['border']};
    font-weight: 600;
    font-size: 12px;
}}

QProgressBar {{
    background-color: {p['bar_bg']};
    border: 1px solid {p['border_strong']};
    border-radius: 9px;
    text-align: center;
    height: 18px;
    color: {p['text']};
    font-size: 11px;
    font-weight: 600;
}}

QProgressBar::chunk {{
    background-color: {p['accent']};
    border-radius: 8px;
}}

QComboBox, QLineEdit {{
    background-color: {p['surface']};
    border: 1px solid {p['border_strong']};
    border-radius: 14px;
    padding: 6px 12px;
    color: {p['text']};
}}

QComboBox:focus, QLineEdit:focus {{
    border: 1px solid {p['accent']};
}}

QComboBox::drop-down {{
    border: none;
    padding-right: 8px;
}}

QComboBox QAbstractItemView {{
    background-color: {p['surface']};
    color: {p['text']};
    border: 1px solid {p['border_strong']};
    selection-background-color: {p['accent_tint']};
    selection-color: {p['text']};
}}

QCheckBox {{
    spacing: 8px;
    color: {p['text']};
}}

QScrollBar:vertical {{
    background: {p['scroll_track']};
    width: 10px;
    border-radius: 5px;
}}

QScrollBar::handle:vertical {{
    background: {p['scroll_handle']};
    border-radius: 5px;
    min-height: 24px;
}}

QScrollBar::handle:vertical:hover {{
    background: {p['scroll_hover']};
}}

QMessageBox {{
    background-color: {p['surface']};
    color: {p['text']};
}}
"""


APP_STYLESHEET = get_stylesheet("system")
