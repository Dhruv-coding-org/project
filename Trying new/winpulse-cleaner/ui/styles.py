"""Clean, high-craft dark slate stylesheet for WinPulse Cleaner."""

APP_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #0F172A;
    color: #F1F5F9;
    font-family: "Segoe UI", system-ui, sans-serif;
    font-size: 13px;
}

QFrame#Sidebar {
    background-color: #111C33;
    border-right: 1px solid #1E293B;
}

QLabel#AppTitle {
    font-size: 18px;
    font-weight: 700;
    color: #F8FAFC;
    padding: 4px 0px;
}

QLabel#AppSubtitle {
    font-size: 11px;
    color: #94A3B8;
}

QLabel#PageTitle {
    font-size: 20px;
    font-weight: 700;
    color: #F8FAFC;
}

QLabel#MutedText {
    color: #94A3B8;
    font-size: 12px;
}

QLabel#BannerInfo {
    background-color: #172554;
    border: 1px solid #1D4ED8;
    border-radius: 6px;
    padding: 10px 14px;
    color: #DBEAFE;
    font-weight: 500;
}

QLabel#BannerSuccess {
    background-color: #064E3B;
    border: 1px solid #059669;
    border-radius: 6px;
    padding: 10px 14px;
    color: #D1FAE5;
    font-weight: 500;
}

QLabel#BannerWarn {
    background-color: #451A03;
    border: 1px solid #D97706;
    border-radius: 6px;
    padding: 10px 14px;
    color: #FEF3C7;
    font-weight: 500;
}

QPushButton#NavBtn {
    text-align: left;
    padding: 10px 14px;
    border-radius: 6px;
    border: none;
    background-color: transparent;
    color: #CBD5E1;
    font-weight: 500;
}

QPushButton#NavBtn:hover {
    background-color: #1E293B;
    color: #F8FAFC;
}

QPushButton#NavBtn:checked {
    background-color: #1D4ED8;
    color: #FFFFFF;
    font-weight: 600;
}

QPushButton#PrimaryBtn {
    background-color: #2563EB;
    color: #FFFFFF;
    border: 1px solid #3B82F6;
    border-radius: 6px;
    padding: 8px 16px;
    font-weight: 600;
}

QPushButton#PrimaryBtn:hover {
    background-color: #1D4ED8;
}

QPushButton#PrimaryBtn:disabled {
    background-color: #1E293B;
    color: #64748B;
    border-color: #334155;
}

QPushButton#DangerBtn {
    background-color: #DC2626;
    color: #FFFFFF;
    border: 1px solid #EF4444;
    border-radius: 6px;
    padding: 8px 16px;
    font-weight: 600;
}

QPushButton#DangerBtn:hover {
    background-color: #B91C1C;
}

QPushButton#DangerBtn:disabled {
    background-color: #1E293B;
    color: #64748B;
    border-color: #334155;
}

QPushButton#SecondaryBtn {
    background-color: #1E293B;
    color: #E2E8F0;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 7px 14px;
    font-weight: 500;
}

QPushButton#SecondaryBtn:hover {
    background-color: #334155;
}

QPushButton#RowDeleteBtn {
    background-color: #7F1D1D;
    color: #FEE2E2;
    border: 1px solid #DC2626;
    border-radius: 4px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}

QPushButton#RowDeleteBtn:hover {
    background-color: #DC2626;
    color: #FFFFFF;
}

QFrame#Card {
    background-color: #1E293B;
    border: 1px solid #334155;
    border-radius: 8px;
}

QTreeWidget, QTableWidget, QListWidget {
    background-color: #0B1220;
    border: 1px solid #334155;
    border-radius: 6px;
    alternate-background-color: #111827;
    selection-background-color: #1E3A8A;
    outline: none;
}

QHeaderView::section {
    background-color: #1E293B;
    color: #CBD5E1;
    padding: 6px 8px;
    border: none;
    border-bottom: 1px solid #334155;
    font-weight: 600;
}

QProgressBar {
    background-color: #1E293B;
    border: 1px solid #334155;
    border-radius: 4px;
    text-align: center;
    height: 18px;
    color: #F8FAFC;
    font-size: 11px;
}

QProgressBar::chunk {
    background-color: #2563EB;
    border-radius: 3px;
}

QComboBox, QLineEdit {
    background-color: #1E293B;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 6px 10px;
    color: #F1F5F9;
}

QCheckBox {
    spacing: 8px;
    color: #E2E8F0;
}
"""
