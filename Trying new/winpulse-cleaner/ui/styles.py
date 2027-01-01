"""Workspace design-system stylesheet for WinPulse Cleaner (Warm Alabaster + Carbon Ink + Terracotta)."""

APP_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #F9F8F5;
    color: #1E1E1C;
    font-family: "Plus Jakarta Sans", "Segoe UI", -apple-system, sans-serif;
    font-size: 13px;
}

QFrame#Sidebar {
    background-color: #FFFFFF;
    border-right: 1px solid #E5E0D8;
}

QLabel#AppTitle {
    font-size: 19px;
    font-weight: 700;
    color: #1E1E1C;
    padding: 4px 0px 0px 0px;
}

QLabel#AppSubtitle {
    font-size: 11px;
    color: #6E6A63;
}

QLabel#PageTitle {
    font-size: 22px;
    font-weight: 700;
    color: #1E1E1C;
    letter-spacing: -0.2px;
}

QLabel#MutedText {
    color: #6E6A63;
    font-size: 12px;
}

QLabel#BannerInfo {
    background-color: #FFFFFF;
    border: 1px solid #DDD8CE;
    border-left: 3px solid #B84A28;
    border-radius: 6px;
    padding: 10px 14px;
    color: #1E1E1C;
    font-weight: 500;
}

QLabel#BannerSuccess {
    background-color: #F2F8F4;
    border: 1px solid #C5DFCE;
    border-left: 3px solid #1E6B45;
    border-radius: 6px;
    padding: 10px 14px;
    color: #164E32;
    font-weight: 500;
}

QLabel#BannerWarn {
    background-color: #FEF8EE;
    border: 1px solid #EED6A8;
    border-left: 3px solid #9A5B13;
    border-radius: 6px;
    padding: 10px 14px;
    color: #6B3F0D;
    font-weight: 500;
}

QPushButton#NavBtn {
    text-align: left;
    padding: 10px 14px;
    border-radius: 6px;
    border: 1px solid transparent;
    background-color: transparent;
    color: #4A4742;
    font-weight: 500;
}

QPushButton#NavBtn:hover {
    background-color: #F2EFE9;
    color: #1E1E1C;
}

QPushButton#NavBtn:checked {
    background-color: #FBF1EE;
    border: 1px solid #E8C5BA;
    color: #B84A28;
    font-weight: 600;
}

QPushButton#PrimaryBtn {
    background-color: #B84A28;
    color: #FFFFFF;
    border: 1px solid #9E3D1F;
    border-radius: 8px;
    padding: 8px 16px;
    font-weight: 600;
}

QPushButton#PrimaryBtn:hover {
    background-color: #A03E20;
}

QPushButton#PrimaryBtn:disabled {
    background-color: #EAE6DF;
    color: #9A958C;
    border-color: #DCD6CC;
}

QPushButton#DangerBtn {
    background-color: #A62B21;
    color: #FFFFFF;
    border: 1px solid #8D2219;
    border-radius: 8px;
    padding: 8px 16px;
    font-weight: 600;
}

QPushButton#DangerBtn:hover {
    background-color: #8D2219;
}

QPushButton#DangerBtn:disabled {
    background-color: #EAE6DF;
    color: #9A958C;
    border-color: #DCD6CC;
}

QPushButton#SecondaryBtn {
    background-color: #FFFFFF;
    color: #1E1E1C;
    border: 1px solid #D8D2C8;
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 500;
}

QPushButton#SecondaryBtn:hover {
    background-color: #F3F0EA;
    border-color: #B84A28;
}

QPushButton#RowDeleteBtn {
    background-color: #FDF2F2;
    color: #A62B21;
    border: 1px solid #E5B9B5;
    border-radius: 4px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}

QPushButton#RowDeleteBtn:hover {
    background-color: #A62B21;
    color: #FFFFFF;
    border-color: #A62B21;
}

QFrame#Card {
    background-color: #FFFFFF;
    border: 1px solid #E5E0D8;
    border-radius: 8px;
}

QTreeWidget, QTableWidget, QListWidget {
    background-color: #FFFFFF;
    border: 1px solid #E5E0D8;
    border-radius: 8px;
    alternate-background-color: #FAF9F6;
    selection-background-color: #FBF1EE;
    selection-color: #1E1E1C;
    color: #1E1E1C;
    gridline-color: #EFECE6;
    outline: none;
}

QTreeWidget::item, QTableWidget::item {
    padding: 4px 6px;
}

QHeaderView::section {
    background-color: #F4F1EB;
    color: #4A4742;
    padding: 7px 8px;
    border: none;
    border-bottom: 1px solid #E5E0D8;
    font-weight: 600;
    font-size: 12px;
}

QProgressBar {
    background-color: #EFECE6;
    border: 1px solid #DDD8CE;
    border-radius: 4px;
    text-align: center;
    height: 18px;
    color: #1E1E1C;
    font-size: 11px;
    font-weight: 600;
}

QProgressBar::chunk {
    background-color: #B84A28;
    border-radius: 3px;
}

QComboBox, QLineEdit {
    background-color: #FFFFFF;
    border: 1px solid #D8D2C8;
    border-radius: 6px;
    padding: 6px 10px;
    color: #1E1E1C;
}

QComboBox:focus, QLineEdit:focus {
    border: 1px solid #B84A28;
}

QCheckBox {
    spacing: 8px;
    color: #1E1E1C;
}

QScrollBar:vertical {
    background: #F4F1EB;
    width: 10px;
    border-radius: 5px;
}

QScrollBar::handle:vertical {
    background: #CFC9BE;
    border-radius: 5px;
    min-height: 24px;
}

QScrollBar::handle:vertical:hover {
    background: #ABA497;
}
"""
