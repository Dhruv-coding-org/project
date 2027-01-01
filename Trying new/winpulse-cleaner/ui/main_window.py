"""Main desktop window for WinPulse Cleaner."""

from __future__ import annotations

import ctypes
import os
from datetime import datetime
from typing import Dict, List, Optional

import psutil
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QIcon
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.duplicates import DuplicateGroup, DuplicateScanResult
from core.memory_cleaner import MemoryOptimizeResult, get_memory_snapshot
from core.safety import (
    DeleteResult,
    delete_permanently,
    format_bytes,
    get_local_drives,
    is_admin,
    load_exclusions,
    load_settings,
    log_activity,
    move_to_recycle_bin,
    read_activity_log,
    relaunch_as_admin,
    save_exclusions,
    save_settings,
)
from core.shadow_cleaner import ShadowCleanResult, ShadowCopyInfo, ShadowStorageInfo
from core.temp_cleaner import CleanOutcome, JunkCategory
from ui.styles import detect_system_is_dark, get_palette, get_stylesheet, resolve_is_dark
from ui.workers import (
    DeletePathsWorker,
    DuplicateScanWorker,
    JunkCleanWorker,
    JunkScanWorker,
    MemoryOptimizeWorker,
    ShadowCleanWorker,
    ShadowListWorker,
)


class WinPulseMainWindow(QMainWindow):
    """Primary desktop application window."""

    def __init__(self, icon_path: Optional[str] = None) -> None:
        super().__init__()
        self.setWindowTitle("WinPulse Cleaner — Local Storage & Memory Optimizer")
        self.resize(1160, 740)
        if icon_path and os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        # Theme state ('system' | 'dark' | 'light')
        self._settings = load_settings()
        self._theme_mode: str = self._settings.get("theme_mode", "system")

        # State
        self._dup_result: Optional[DuplicateScanResult] = None
        self._all_dup_paths: List[str] = []
        self._junk_categories: List[JunkCategory] = []
        self._custom_scan_folders: List[str] = []
        self._workers: List[object] = []

        self._build_ui()
        self._apply_theme()
        self._refresh_overview()
        self._refresh_exclusions_ui()
        self._refresh_history_ui()

        # Adapt automatically when Windows switches Light/Dark theme while in System mode
        app = QGuiApplication.instance()
        if app is not None and hasattr(app.styleHints(), "colorSchemeChanged"):
            app.styleHints().colorSchemeChanged.connect(self._on_system_theme_changed)

        # Live RAM monitor every 2 seconds
        self._ram_timer = QTimer(self)
        self._ram_timer.timeout.connect(self._update_ram_meters)
        self._ram_timer.start(2000)
        self._update_ram_meters()

        # Fast startup pre-scan (Temp ~2s + Shadow Copies ~1s) without blocking startup
        QTimer.singleShot(250, self._run_startup_prescan)

    # ------------------------------------------------------------------ UI Shell
    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        main_layout = QHBoxLayout(root)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Sidebar
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(235)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(16, 20, 16, 16)
        sb_layout.setSpacing(6)

        title = QLabel("WinPulse Cleaner")
        title.setObjectName("AppTitle")
        subtitle = QLabel("Local Disk, Duplicate & RAM Utility")
        subtitle.setObjectName("AppSubtitle")
        sb_layout.addWidget(title)
        sb_layout.addWidget(subtitle)
        sb_layout.addSpacing(14)

        self._nav_buttons: List[QPushButton] = []
        nav_items = [
            "Overview",
            "Duplicate Finder",
            "Temp & Junk Cleaner",
            "Shadow Memory (VSS)",
            "RAM Optimizer",
            "Exclusions & Logs",
        ]
        for idx, label in enumerate(nav_items):
            btn = QPushButton(label)
            btn.setObjectName("NavBtn")
            btn.setCheckable(True)
            btn.clicked.connect(lambda checked, i=idx: self._switch_page(i))
            sb_layout.addWidget(btn)
            self._nav_buttons.append(btn)

        sb_layout.addStretch()

        # Adaptive Theme Toggle Button (cycles System -> Dark -> Light -> System)
        self._theme_btn = QPushButton()
        self._theme_btn.setObjectName("ThemeToggleBtn")
        self._theme_btn.clicked.connect(self._on_toggle_theme)
        sb_layout.addWidget(self._theme_btn)
        sb_layout.addSpacing(8)

        # Admin status & UAC relaunch button
        self._admin_label = QLabel()
        self._admin_label.setAlignment(Qt.AlignCenter)
        self._admin_label.setWordWrap(True)
        sb_layout.addWidget(self._admin_label)

        self._uac_btn = QPushButton("Relaunch as Admin")
        self._uac_btn.setObjectName("SecondaryBtn")
        self._uac_btn.clicked.connect(self._on_relaunch_admin)
        sb_layout.addWidget(self._uac_btn)
        self._update_admin_badge()

        # Stacked Pages
        self._stack = QStackedWidget()
        self._stack.addWidget(self._build_overview_page())
        self._stack.addWidget(self._build_duplicates_page())
        self._stack.addWidget(self._build_temp_page())
        self._stack.addWidget(self._build_shadow_page())
        self._stack.addWidget(self._build_ram_page())
        self._stack.addWidget(self._build_exclusions_page())

        main_layout.addWidget(sidebar)
        main_layout.addWidget(self._stack, 1)

        self._switch_page(0)

    def _switch_page(self, index: int) -> None:
        self._stack.setCurrentIndex(index)
        for i, btn in enumerate(self._nav_buttons):
            btn.setChecked(i == index)
        if index == 3:
            self._refresh_shadow_copies()
        elif index == 5:
            self._refresh_history_ui()

    def _palette(self) -> dict:
        return get_palette(self._theme_mode)

    def _apply_win32_titlebar_theme(self, is_dark: bool) -> None:
        if os.name != "nt":
            return
        try:
            hwnd = int(self.winId())
            val = ctypes.c_int(1 if is_dark else 0)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), ctypes.sizeof(val))
        except Exception:
            pass

    def _apply_theme(self) -> None:
        self.setStyleSheet(get_stylesheet(self._theme_mode))
        is_dark = resolve_is_dark(self._theme_mode)
        self._apply_win32_titlebar_theme(is_dark)

        if self._theme_mode == "system":
            sys_name = "Dark" if detect_system_is_dark() else "Light"
            self._theme_btn.setText(f"Theme: System ({sys_name})")
        elif self._theme_mode == "dark":
            self._theme_btn.setText("Theme: Dark")
        else:
            self._theme_btn.setText("Theme: Light")

        self._update_admin_badge()
        if self._dup_result is not None:
            self._recolor_dup_tree()

    def _recolor_dup_tree(self) -> None:
        pal = self._palette()
        for i in range(self._dup_tree.topLevelItemCount()):
            parent = self._dup_tree.topLevelItem(i)
            for j in range(parent.childCount()):
                ch = parent.child(j)
                status = ch.text(1)
                if status.startswith("KEEP"):
                    ch.setForeground(1, QColor(pal["success"]))
                elif status == "DUPLICATE":
                    ch.setForeground(1, QColor(pal["danger"]))
                elif status == "EMPTY FOLDER":
                    ch.setForeground(1, QColor(pal["warn"]))

    def _on_toggle_theme(self) -> None:
        order = ["system", "dark", "light"]
        idx = order.index(self._theme_mode) if self._theme_mode in order else 0
        self._theme_mode = order[(idx + 1) % len(order)]
        self._settings["theme_mode"] = self._theme_mode
        save_settings(self._settings)
        self._apply_theme()

    def _on_system_theme_changed(self, *args) -> None:
        if self._theme_mode == "system":
            self._apply_theme()

    def _update_admin_badge(self) -> None:
        pal = self._palette()
        if is_admin():
            self._admin_label.setText("Administrator Mode\nAll deep features unlocked")
            self._admin_label.setStyleSheet(f"color: {pal['success']}; font-size: 11px; font-weight: 600;")
            self._uac_btn.setVisible(False)
        else:
            self._admin_label.setText("Standard User\nAdmin needed for VSS & RAM")
            self._admin_label.setStyleSheet(f"color: {pal['warn']}; font-size: 11px; font-weight: 600;")
            self._uac_btn.setVisible(True)

    def _on_relaunch_admin(self) -> None:
        if relaunch_as_admin():
            self.close()
        else:
            QMessageBox.warning(self, "UAC Cancelled", "Administrator elevation was cancelled or failed.")

    # ------------------------------------------------------------------ Page 0: Overview
    def _build_overview_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(16)

        hdr = QLabel("System Storage & Memory Overview")
        hdr.setObjectName("PageTitle")
        layout.addWidget(hdr)

        sub = QLabel(
            "All deletions go safely to the Windows Recycle Bin first. "
            "Windows OS and Program Files directories are automatically protected."
        )
        sub.setObjectName("MutedText")
        layout.addWidget(sub)

        # Drives container
        self._drives_container = QVBoxLayout()
        self._drives_container.setSpacing(10)
        layout.addLayout(self._drives_container)

        # RAM Overview Card
        ram_card = QFrame()
        ram_card.setObjectName("Card")
        rc_lay = QVBoxLayout(ram_card)
        rc_lay.setContentsMargins(16, 14, 16, 14)
        self._ov_ram_title = QLabel("Live Physical Memory (RAM)")
        self._ov_ram_title.setStyleSheet("font-weight: 600; font-size: 14px;")
        self._ov_ram_bar = QProgressBar()
        self._ov_ram_detail = QLabel()
        self._ov_ram_detail.setObjectName("MutedText")
        rc_lay.addWidget(self._ov_ram_title)
        rc_lay.addWidget(self._ov_ram_bar)
        rc_lay.addWidget(self._ov_ram_detail)
        layout.addWidget(ram_card)

        # Quick 1-Click Clean Ready Card
        ready_card = QFrame()
        ready_card.setObjectName("Card")
        rd_lay = QVBoxLayout(ready_card)
        rd_lay.setContentsMargins(16, 14, 16, 14)
        rd_lay.setSpacing(10)

        rd_title = QLabel("Ready to Clean — One Button Away")
        rd_title.setStyleSheet("font-weight: 700; font-size: 15px;")
        rd_lay.addWidget(rd_title)

        self._ov_ready_status = QLabel("Auto-scanning drives, temp caches, and shadow copies...")
        self._ov_ready_status.setObjectName("BannerInfo")
        rd_lay.addWidget(self._ov_ready_status)

        actions_row = QHBoxLayout()
        actions_row.setSpacing(10)
        self._ov_del_dups_btn = QPushButton("Scan Duplicates")
        self._ov_del_dups_btn.setObjectName("PrimaryBtn")
        self._ov_del_dups_btn.clicked.connect(lambda: (self._switch_page(1), self._on_scan_duplicates() if not self._dup_result else self._on_delete_all_duplicates()))

        self._ov_clean_temp_btn = QPushButton("Clean Temp & Caches")
        self._ov_clean_temp_btn.setObjectName("DangerBtn")
        self._ov_clean_temp_btn.setEnabled(False)
        self._ov_clean_temp_btn.clicked.connect(lambda: (self._switch_page(2), self._on_clean_junk()))

        self._ov_clean_vss_btn = QPushButton("Clean Shadow Copies")
        self._ov_clean_vss_btn.setObjectName("SecondaryBtn")
        self._ov_clean_vss_btn.clicked.connect(lambda: (self._switch_page(3), self._on_clean_shadows()))

        b_ram = QPushButton("Optimize RAM")
        b_ram.setObjectName("PrimaryBtn")
        b_ram.clicked.connect(lambda: (self._switch_page(4), self._on_optimize_ram()))

        actions_row.addWidget(self._ov_del_dups_btn)
        actions_row.addWidget(self._ov_clean_temp_btn)
        actions_row.addWidget(self._ov_clean_vss_btn)
        actions_row.addWidget(b_ram)
        rd_lay.addLayout(actions_row)
        layout.addWidget(ready_card)
        layout.addStretch()
        return page

    def _run_startup_prescan(self) -> None:
        self._on_scan_junk()
        self._refresh_shadow_copies()

    def _update_overview_ready_banner(self) -> None:
        dup_bytes = self._dup_result.total_reclaimable_bytes if self._dup_result else 0
        temp_bytes = sum(c.estimated_bytes for c in self._junk_categories if c.selected)
        total = dup_bytes + temp_bytes
        self._ov_ready_status.setText(
            f"Total Space Ready to Free: {format_bytes(total)}  "
            f"(Duplicates: {format_bytes(dup_bytes)} | Temp & Caches: {format_bytes(temp_bytes)})"
        )

    def _refresh_overview(self) -> None:
        while self._drives_container.count():
            item = self._drives_container.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        for drive in get_local_drives():
            try:
                usage = psutil.disk_usage(drive)
            except OSError:
                continue
            card = QFrame()
            card.setObjectName("Card")
            lay = QVBoxLayout(card)
            lay.setContentsMargins(16, 12, 16, 12)
            top = QHBoxLayout()
            lbl = QLabel(f"Local Drive ({drive})")
            lbl.setStyleSheet("font-weight: 600; font-size: 14px;")
            stat = QLabel(
                f"{format_bytes(usage.free)} free of {format_bytes(usage.total)} ({usage.percent:.1f}% used)"
            )
            stat.setObjectName("MutedText")
            top.addWidget(lbl)
            top.addStretch()
            top.addWidget(stat)

            bar = QProgressBar()
            bar.setValue(int(usage.percent))
            lay.addLayout(top)
            lay.addWidget(bar)
            self._drives_container.addWidget(card)

    # ------------------------------------------------------------------ Page 1: Duplicate Finder
    def _build_duplicates_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(12)

        hdr = QLabel("Exact Duplicate File & Folder Finder")
        hdr.setObjectName("PageTitle")
        layout.addWidget(hdr)

        # Scope & Rule controls
        ctrl_card = QFrame()
        ctrl_card.setObjectName("Card")
        ctrl_lay = QVBoxLayout(ctrl_card)
        ctrl_lay.setContentsMargins(14, 12, 14, 12)
        ctrl_lay.setSpacing(8)

        scope_row = QHBoxLayout()
        scope_row.addWidget(QLabel("Scan Scope:"))
        self._drive_checks: Dict[str, QCheckBox] = {}
        for d in get_local_drives():
            cb = QCheckBox(d)
            cb.setChecked(True)
            self._drive_checks[d] = cb
            scope_row.addWidget(cb)

        add_folder_btn = QPushButton("+ Add Folder")
        add_folder_btn.setObjectName("SecondaryBtn")
        add_folder_btn.clicked.connect(self._on_add_custom_folder)
        scope_row.addWidget(add_folder_btn)

        clear_folders_btn = QPushButton("Reset Scope")
        clear_folders_btn.setObjectName("SecondaryBtn")
        clear_folders_btn.clicked.connect(self._on_reset_scan_scope)
        scope_row.addWidget(clear_folders_btn)
        scope_row.addStretch()
        ctrl_lay.addLayout(scope_row)

        self._custom_scope_lbl = QLabel("OS & Program Files are auto-protected during all-drive scans.")
        self._custom_scope_lbl.setObjectName("MutedText")
        ctrl_lay.addWidget(self._custom_scope_lbl)

        opts_row = QHBoxLayout()
        opts_row.addWidget(QLabel("Original Keep Rule:"))
        self._keep_rule_combo = QComboBox()
        self._keep_rule_combo.addItem("Keep Newest Modified (Recommended)", "newest")
        self._keep_rule_combo.addItem("Keep Oldest Modified", "oldest")
        self._keep_rule_combo.addItem("Keep Shortest Path", "shortest")
        opts_row.addWidget(self._keep_rule_combo)

        self._chk_dup_folders = QCheckBox("Detect Duplicate Folders")
        self._chk_dup_folders.setChecked(True)
        self._chk_empty_folders = QCheckBox("Detect Empty Folders")
        self._chk_empty_folders.setChecked(True)
        opts_row.addWidget(self._chk_dup_folders)
        opts_row.addWidget(self._chk_empty_folders)
        opts_row.addStretch()

        self._scan_dup_btn = QPushButton("Scan for Duplicates")
        self._scan_dup_btn.setObjectName("PrimaryBtn")
        self._scan_dup_btn.clicked.connect(self._on_scan_duplicates)

        self._cancel_dup_btn = QPushButton("Cancel")
        self._cancel_dup_btn.setObjectName("SecondaryBtn")
        self._cancel_dup_btn.setEnabled(False)
        self._cancel_dup_btn.clicked.connect(self._on_cancel_duplicates)

        opts_row.addWidget(self._scan_dup_btn)
        opts_row.addWidget(self._cancel_dup_btn)
        ctrl_lay.addLayout(opts_row)
        layout.addWidget(ctrl_card)

        # Progress + Dry-Run Banner
        self._dup_progress = QProgressBar()
        self._dup_progress.setVisible(False)
        layout.addWidget(self._dup_progress)

        self._dup_banner = QLabel("Run a scan to preview exact duplicate files, folders, and reclaimable space.")
        self._dup_banner.setObjectName("BannerInfo")
        layout.addWidget(self._dup_banner)

        # Results Tree
        self._dup_tree = QTreeWidget()
        self._dup_tree.setColumnCount(5)
        self._dup_tree.setHeaderLabels(["Item / File Path", "Status", "Size", "Modified", "Action"])
        self._dup_tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self._dup_tree.setColumnWidth(1, 130)
        self._dup_tree.setColumnWidth(2, 95)
        self._dup_tree.setColumnWidth(3, 140)
        self._dup_tree.setColumnWidth(4, 100)
        self._dup_tree.setAlternatingRowColors(True)
        layout.addWidget(self._dup_tree, 1)

        # Bottom Bulk Action Bar
        bot = QHBoxLayout()
        bot.setSpacing(12)
        self._dup_instant_chk = QCheckBox("Instant permanent delete (skip Recycle Bin for maximum speed)")
        self._dup_instant_chk.setChecked(False)
        self._dup_delete_all_btn = QPushButton("Delete All Checked Duplicates")
        self._dup_delete_all_btn.setObjectName("DangerBtn")
        self._dup_delete_all_btn.setEnabled(False)
        self._dup_delete_all_btn.clicked.connect(self._on_delete_all_duplicates)
        bot.addWidget(self._dup_instant_chk)
        bot.addStretch()
        bot.addWidget(self._dup_delete_all_btn)
        layout.addLayout(bot)
        return page

    def _on_add_custom_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Folder to Scan")
        if folder and folder not in self._custom_scan_folders:
            self._custom_scan_folders.append(folder)
            # Uncheck full drives if user picks specific folders for faster targeted scan
            for cb in self._drive_checks.values():
                cb.setChecked(False)
            self._custom_scope_lbl.setText("Custom folders: " + " | ".join(self._custom_scan_folders))

    def _on_reset_scan_scope(self) -> None:
        self._custom_scan_folders.clear()
        for cb in self._drive_checks.values():
            cb.setChecked(True)
        self._custom_scope_lbl.setText("OS & Program Files are auto-protected during all-drive scans.")

    def _on_scan_duplicates(self) -> None:
        roots = [d for d, cb in self._drive_checks.items() if cb.isChecked()] + self._custom_scan_folders
        if not roots:
            QMessageBox.warning(self, "No Scope Selected", "Select at least one drive or add a folder to scan.")
            return

        self._dup_tree.clear()
        self._dup_delete_all_btn.setEnabled(False)
        self._scan_dup_btn.setEnabled(False)
        self._cancel_dup_btn.setEnabled(True)
        self._dup_progress.setVisible(True)
        self._dup_progress.setValue(0)
        self._dup_banner.setText("Scanning drives for exact SHA-256 duplicates...")

        worker = DuplicateScanWorker(
            roots=roots,
            keep_rule=self._keep_rule_combo.currentData(),
            include_folders=self._chk_dup_folders.isChecked(),
            include_empty=self._chk_empty_folders.isChecked(),
        )
        worker.progress.connect(lambda msg, pct: (self._dup_banner.setText(msg), self._dup_progress.setValue(pct)))
        worker.finished_scan.connect(self._on_duplicates_ready)
        self._dup_worker = worker
        worker.start()

    def _on_cancel_duplicates(self) -> None:
        if hasattr(self, "_dup_worker") and self._dup_worker.isRunning():
            self._dup_worker.cancel()
            self._dup_banner.setText("Cancelling scan...")

    def _on_duplicates_ready(self, res: DuplicateScanResult) -> None:
        self._dup_result = res
        self._scan_dup_btn.setEnabled(True)
        self._cancel_dup_btn.setEnabled(False)
        self._dup_progress.setVisible(False)
        self._populate_duplicate_tree(res)

    def _populate_duplicate_tree(self, res: DuplicateScanResult) -> None:
        self._dup_tree.setUpdatesEnabled(False)
        self._dup_tree.clear()
        self._all_dup_paths = []

        # Collect all duplicate paths for bulk deletion even if tree display is capped
        for fg in res.file_groups:
            for e in fg.entries:
                if not e.is_original:
                    self._all_dup_paths.append(e.path)
        for dg in res.folder_groups:
            for e in dg.entries:
                if not e.is_original:
                    self._all_dup_paths.append(e.path)
        self._all_dup_paths.extend(res.empty_folders)

        MAX_RENDERED_GROUPS = 400
        rendered_groups = 0

        def add_group(group: DuplicateGroup, kind_label: str) -> None:
            nonlocal rendered_groups
            if rendered_groups >= MAX_RENDERED_GROUPS:
                return
            rendered_groups += 1
            parent = QTreeWidgetItem(self._dup_tree)
            base_name = os.path.basename(group.entries[0].path) or group.entries[0].path
            parent.setText(0, f"[{kind_label}] {base_name} ({len(group.entries)} copies)")
            parent.setText(1, f"{group.duplicate_count} duplicate(s)")
            parent.setText(2, format_bytes(group.reclaimable_bytes))
            parent.setExpanded(rendered_groups <= 50)

            for entry in group.entries:
                child = QTreeWidgetItem(parent)
                child.setText(0, entry.path)
                child.setText(2, format_bytes(entry.size))
                mtime_str = datetime.fromtimestamp(entry.mtime).strftime("%Y-%m-%d %H:%M") if entry.mtime else ""
                child.setText(3, mtime_str)
                child.setData(0, Qt.UserRole, entry.path)

                if entry.is_original:
                    child.setText(1, "KEEP (Original)")
                    child.setForeground(1, QColor(self._palette()["success"]))
                    child.setCheckState(0, Qt.Unchecked)
                else:
                    child.setText(1, "DUPLICATE")
                    child.setForeground(1, QColor(self._palette()["danger"]))
                    child.setCheckState(0, Qt.Checked)

                    if rendered_groups <= 200:
                        btn = QPushButton("Delete")
                        btn.setObjectName("RowDeleteBtn")
                        btn.clicked.connect(lambda _=False, p=entry.path, item=child: self._on_delete_single_dup(p, item))
                        self._dup_tree.setItemWidget(child, 4, btn)

        for fg in res.file_groups:
            add_group(fg, "FILE")
        for dg in res.folder_groups:
            add_group(dg, "FOLDER")

        if res.empty_folders:
            ep = QTreeWidgetItem(self._dup_tree)
            ep.setText(0, f"[EMPTY FOLDERS] ({len(res.empty_folders)} folders)")
            ep.setText(1, "Cleanable")
            ep.setText(2, "0 B")
            ep.setExpanded(False)
            for idx, ef in enumerate(res.empty_folders[:300]):
                ch = QTreeWidgetItem(ep)
                ch.setText(0, ef)
                ch.setText(1, "EMPTY FOLDER")
                ch.setForeground(1, QColor(self._palette()["warn"]))
                ch.setText(2, "0 B")
                ch.setCheckState(0, Qt.Checked)
                ch.setData(0, Qt.UserRole, ef)
                if idx < 100:
                    btn = QPushButton("Delete")
                    btn.setObjectName("RowDeleteBtn")
                    btn.clicked.connect(lambda _=False, p=ef, item=ch: self._on_delete_single_dup(p, item))
                    self._dup_tree.setItemWidget(ch, 4, btn)

        self._dup_tree.setUpdatesEnabled(True)

        total_dups = sum(g.duplicate_count for g in res.file_groups) + sum(
            g.duplicate_count for g in res.folder_groups
        )
        reclaim_str = format_bytes(res.total_reclaimable_bytes)
        self._dup_banner.setText(
            f"Dry-Run Summary: Scanned {res.scanned_files:,} files & {res.scanned_dirs:,} folders | "
            f"Found {total_dups} duplicate(s) + {len(res.empty_folders)} empty folder(s) | "
            f"Reclaimable Space: {reclaim_str}"
        )
        has_items = total_dups > 0 or len(res.empty_folders) > 0
        self._dup_delete_all_btn.setEnabled(has_items)
        if has_items:
            self._ov_del_dups_btn.setObjectName("DangerBtn")
            self._ov_del_dups_btn.setText(f"Delete Duplicates ({reclaim_str})")
            self._ov_del_dups_btn.setEnabled(True)
        else:
            self._ov_del_dups_btn.setObjectName("PrimaryBtn")
            self._ov_del_dups_btn.setText("Scan Duplicates")
            self._ov_del_dups_btn.setEnabled(True)
        self._ov_del_dups_btn.style().unpolish(self._ov_del_dups_btn)
        self._ov_del_dups_btn.style().polish(self._ov_del_dups_btn)
        self._update_overview_ready_banner()

    def _on_delete_single_dup(self, path: str, tree_item: QTreeWidgetItem) -> None:
        permanent = self._dup_instant_chk.isChecked()
        res = delete_permanently([path]) if permanent else move_to_recycle_bin([path])
        if res.deleted_paths:
            log_activity("delete_duplicate", "Duplicate Finder", 1, res.freed_bytes, details=path)
            parent = tree_item.parent()
            if parent:
                parent.removeChild(tree_item)
                if parent.childCount() <= 1 and not parent.text(0).startswith("[EMPTY"):
                    idx = self._dup_tree.indexOfTopLevelItem(parent)
                    if idx >= 0:
                        self._dup_tree.takeTopLevelItem(idx)
            mode_txt = "Deleted" if permanent else "Moved to Recycle Bin"
            self._dup_banner.setText(f"{mode_txt}: freed {format_bytes(res.freed_bytes)}.")
            self._refresh_overview()
        else:
            err = res.failed[0][1] if res.failed else "Unknown error"
            QMessageBox.warning(self, "Could Not Delete", f"Skipped {path}:\n{err}")

    def _on_delete_all_duplicates(self) -> None:
        checked_set: List[str] = []
        unchecked_set: set[str] = set()
        for i in range(self._dup_tree.topLevelItemCount()):
            parent = self._dup_tree.topLevelItem(i)
            for j in range(parent.childCount()):
                ch = parent.child(j)
                p = ch.data(0, Qt.UserRole)
                if not p:
                    continue
                if ch.checkState(0) == Qt.Checked:
                    checked_set.append(p)
                else:
                    unchecked_set.add(p)

        # Include any non-rendered duplicate paths beyond MAX_RENDERED_GROUPS
        seen = set(checked_set)
        paths_to_delete = list(checked_set)
        for p in self._all_dup_paths:
            if p not in seen and p not in unchecked_set:
                paths_to_delete.append(p)
                seen.add(p)

        if not paths_to_delete:
            QMessageBox.information(self, "Nothing Checked", "No duplicate items are checked for deletion.")
            return

        permanent = self._dup_instant_chk.isChecked()
        action_desc = "Permanently delete" if permanent else "Move to the Windows Recycle Bin"
        reply = QMessageBox.question(
            self,
            "Confirm Safe Cleanup",
            f"{action_desc}: {len(paths_to_delete):,} checked duplicate/empty item(s)?\n\n"
            "Original copies will remain completely intact.",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        self._dup_delete_all_btn.setEnabled(False)
        self._scan_dup_btn.setEnabled(False)
        self._dup_progress.setVisible(True)
        self._dup_progress.setValue(0)
        self._dup_banner.setText(
            f"{'Deleting' if permanent else 'Moving'} {len(paths_to_delete):,} items..."
        )

        worker = DeletePathsWorker(paths_to_delete, permanent=permanent)
        worker.progress.connect(lambda msg, pct: (self._dup_banner.setText(msg), self._dup_progress.setValue(pct)))
        worker.finished_delete.connect(self._on_bulk_dup_deleted)
        self._workers.append(worker)
        worker.start()

    def _on_bulk_dup_deleted(self, res: DeleteResult) -> None:
        self._scan_dup_btn.setEnabled(True)
        self._dup_progress.setVisible(False)
        self._all_dup_paths = []
        self._dup_result = None
        self._ov_del_dups_btn.setObjectName("PrimaryBtn")
        self._ov_del_dups_btn.setText("Scan Duplicates")
        self._ov_del_dups_btn.setEnabled(True)
        self._ov_del_dups_btn.style().unpolish(self._ov_del_dups_btn)
        self._ov_del_dups_btn.style().polish(self._ov_del_dups_btn)
        self._update_overview_ready_banner()
        log_activity(
            "delete_duplicates_bulk",
            "Duplicate Finder",
            len(res.deleted_paths),
            res.freed_bytes,
            details=f"{len(res.failed)} skipped",
        )
        self._dup_banner.setText(
            f"Done! Moved {len(res.deleted_paths):,} duplicate(s) to Recycle Bin "
            f"(Freed {format_bytes(res.freed_bytes)}, {len(res.failed)} skipped)."
        )
        self._dup_tree.clear()
        self._refresh_overview()

    # ------------------------------------------------------------------ Page 2: Temp & Junk Cleaner
    def _build_temp_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(12)

        hdr = QLabel("Windows Temp, Browser & System Cache Cleaner")
        hdr.setObjectName("PageTitle")
        layout.addWidget(hdr)

        self._junk_banner = QLabel("Click 'Preview / Scan Junk' to calculate exact space before cleaning.")
        self._junk_banner.setObjectName("BannerInfo")
        layout.addWidget(self._junk_banner)

        self._junk_progress = QProgressBar()
        self._junk_progress.setVisible(False)
        layout.addWidget(self._junk_progress)

        self._junk_table = QTableWidget(0, 4)
        self._junk_table.setHorizontalHeaderLabels(["Category", "Description", "Items", "Estimated Size"])
        self._junk_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self._junk_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self._junk_table.setColumnWidth(2, 85)
        self._junk_table.setColumnWidth(3, 120)
        self._junk_table.setAlternatingRowColors(True)
        layout.addWidget(self._junk_table, 1)

        row = QHBoxLayout()
        row.setSpacing(10)
        self._scan_junk_btn = QPushButton("Preview / Scan Junk")
        self._scan_junk_btn.setObjectName("PrimaryBtn")
        self._scan_junk_btn.clicked.connect(self._on_scan_junk)

        self._junk_instant_chk = QCheckBox("Fast direct delete (recommended for disposable caches)")
        self._junk_instant_chk.setChecked(True)

        self._clean_junk_btn = QPushButton("Clean Selected")
        self._clean_junk_btn.setObjectName("DangerBtn")
        self._clean_junk_btn.setEnabled(False)
        self._clean_junk_btn.clicked.connect(self._on_clean_junk)

        row.addWidget(self._scan_junk_btn)
        row.addWidget(self._junk_instant_chk)
        row.addStretch()
        row.addWidget(self._clean_junk_btn)
        layout.addLayout(row)
        return page

    def _on_scan_junk(self) -> None:
        self._scan_junk_btn.setEnabled(False)
        self._clean_junk_btn.setEnabled(False)
        self._junk_progress.setVisible(True)
        self._junk_progress.setValue(0)

        worker = JunkScanWorker()
        worker.progress.connect(lambda msg, pct: (self._junk_banner.setText(msg), self._junk_progress.setValue(pct)))
        worker.finished_scan.connect(self._on_junk_scanned)
        self._workers.append(worker)
        worker.start()

    def _on_junk_scanned(self, categories: List[JunkCategory]) -> None:
        self._junk_categories = categories
        self._scan_junk_btn.setEnabled(True)
        self._junk_progress.setVisible(False)
        self._junk_table.setRowCount(len(categories))

        total_bytes = 0
        for row, cat in enumerate(categories):
            chk_item = QTableWidgetItem(cat.name)
            chk_item.setFlags(chk_item.flags() | Qt.ItemIsUserCheckable)
            chk_item.setCheckState(Qt.Checked if cat.selected else Qt.Unchecked)
            self._junk_table.setItem(row, 0, chk_item)

            desc = cat.description + (" [Admin recommended]" if cat.requires_admin and not is_admin() else "")
            self._junk_table.setItem(row, 1, QTableWidgetItem(desc))
            self._junk_table.setItem(row, 2, QTableWidgetItem(f"{cat.item_count:,}"))
            self._junk_table.setItem(row, 3, QTableWidgetItem(format_bytes(cat.estimated_bytes)))
            total_bytes += cat.estimated_bytes

        self._junk_banner.setText(f"Dry-Run Complete: {format_bytes(total_bytes)} of temporary & cache data found.")
        self._clean_junk_btn.setEnabled(total_bytes > 0)
        self._ov_clean_temp_btn.setText(f"Clean Temp ({format_bytes(total_bytes)})")
        self._ov_clean_temp_btn.setEnabled(total_bytes > 0)
        self._update_overview_ready_banner()

    def _on_clean_junk(self) -> None:
        for row, cat in enumerate(self._junk_categories):
            item = self._junk_table.item(row, 0)
            cat.selected = bool(item and item.checkState() == Qt.Checked)

        selected = [c for c in self._junk_categories if c.selected]
        if not selected:
            QMessageBox.information(self, "Nothing Selected", "Check at least one category to clean.")
            return

        est = sum(c.estimated_bytes for c in selected)
        reply = QMessageBox.question(
            self,
            "Confirm Cleanup",
            f"Clean {len(selected)} selected categories (up to {format_bytes(est)})?\n"
            "Files in use by running apps will be safely skipped.",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        self._clean_junk_btn.setEnabled(False)
        self._scan_junk_btn.setEnabled(False)
        self._junk_progress.setVisible(True)

        worker = JunkCleanWorker(self._junk_categories, permanent=self._junk_instant_chk.isChecked())
        worker.progress.connect(lambda msg, pct: (self._junk_banner.setText(msg), self._junk_progress.setValue(pct)))
        worker.finished_clean.connect(self._on_junk_cleaned)
        self._workers.append(worker)
        worker.start()

    def _on_junk_cleaned(self, out: CleanOutcome) -> None:
        self._scan_junk_btn.setEnabled(True)
        self._junk_progress.setVisible(False)
        self._junk_banner.setText(
            f"Cleanup Complete: Freed {format_bytes(out.freed_bytes)} "
            f"({out.deleted_items:,} items cleaned, {out.skipped_items} in-use/skipped)."
        )
        self._refresh_overview()
        self._on_scan_junk()

    # ------------------------------------------------------------------ Page 3: Shadow Memory (VSS)
    def _build_shadow_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(12)

        hdr = QLabel("Windows Shadow Memory (Volume Shadow Copies & Restore Points)")
        hdr.setObjectName("PageTitle")
        layout.addWidget(hdr)

        self._vss_banner = QLabel(
            "Safety Policy: Always keeps your newest System Restore point intact and removes only older snapshots."
        )
        self._vss_banner.setObjectName("BannerInfo")
        layout.addWidget(self._vss_banner)

        self._vss_storage_lbl = QLabel("Shadow Storage: Refreshing...")
        self._vss_storage_lbl.setObjectName("MutedText")
        layout.addWidget(self._vss_storage_lbl)

        self._vss_table = QTableWidget(0, 4)
        self._vss_table.setHorizontalHeaderLabels(["Created Date", "Policy", "Volume", "Shadow Copy ID"])
        self._vss_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self._vss_table.setColumnWidth(0, 160)
        self._vss_table.setColumnWidth(1, 140)
        self._vss_table.setColumnWidth(2, 180)
        self._vss_table.setAlternatingRowColors(True)
        layout.addWidget(self._vss_table, 1)

        row = QHBoxLayout()
        refresh_btn = QPushButton("Refresh Shadow Copies")
        refresh_btn.setObjectName("SecondaryBtn")
        refresh_btn.clicked.connect(self._refresh_shadow_copies)

        self._vss_clean_btn = QPushButton("Clean Older Shadow Copies (Keep Latest)")
        self._vss_clean_btn.setObjectName("DangerBtn")
        self._vss_clean_btn.clicked.connect(self._on_clean_shadows)

        row.addWidget(refresh_btn)
        row.addStretch()
        row.addWidget(self._vss_clean_btn)
        layout.addLayout(row)
        return page

    def _refresh_shadow_copies(self) -> None:
        worker = ShadowListWorker()
        worker.finished_list.connect(self._on_shadows_listed)
        self._workers.append(worker)
        worker.start()

    def _on_shadows_listed(
        self,
        shadows: List[ShadowCopyInfo],
        storage: List[ShadowStorageInfo],
        err: Optional[str],
    ) -> None:
        self._vss_table.setRowCount(len(shadows))
        for r, sh in enumerate(shadows):
            self._vss_table.setItem(r, 0, QTableWidgetItem(sh.install_date))
            pol = QTableWidgetItem("KEEP (Latest)" if sh.is_latest else "OLDER (Cleanable)")
            pol.setForeground(QColor(self._palette()["success"] if sh.is_latest else self._palette()["warn"]))
            self._vss_table.setItem(r, 1, pol)
            self._vss_table.setItem(r, 2, QTableWidgetItem(sh.volume))
            self._vss_table.setItem(r, 3, QTableWidgetItem(sh.shadow_id))

        if storage:
            parts = [f"{s.volume}: Used {s.used_text} / Max {s.max_text}" for s in storage]
            self._vss_storage_lbl.setText("Shadow Storage: " + " | ".join(parts))
        elif not is_admin():
            self._vss_storage_lbl.setText("Shadow Storage: Relaunch as Admin to view exact VSS disk allocation.")
        else:
            self._vss_storage_lbl.setText("Shadow Storage: No shadow storage associations reported.")

        if err:
            self._vss_banner.setText(err)
        elif len(shadows) <= 1:
            self._vss_banner.setText(f"Found {len(shadows)} shadow copy. Nothing older to clean.")
        else:
            self._vss_banner.setText(
                f"Found {len(shadows)} shadow copies. {len(shadows) - 1} older snapshot(s) can be safely removed while keeping the latest."
            )

    def _on_clean_shadows(self) -> None:
        if not is_admin():
            reply = QMessageBox.question(
                self,
                "Administrator Privileges Required",
                "Cleaning Windows Shadow Copies requires Administrator privileges.\n"
                "Relaunch WinPulse Cleaner as Administrator now?",
                QMessageBox.Yes | QMessageBox.No,
            )
            if reply == QMessageBox.Yes:
                self._on_relaunch_admin()
            return

        reply = QMessageBox.question(
            self,
            "Confirm Shadow Copy Cleanup",
            "Delete all older Volume Shadow Copies while keeping the newest Restore Point intact?\n"
            "This cannot be undone, but your latest restore point and current files remain untouched.",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        self._vss_clean_btn.setEnabled(False)
        worker = ShadowCleanWorker()
        worker.finished_clean.connect(self._on_shadows_cleaned)
        self._workers.append(worker)
        worker.start()

    def _on_shadows_cleaned(self, res: ShadowCleanResult) -> None:
        self._vss_clean_btn.setEnabled(True)
        self._vss_banner.setText(res.message)
        self._refresh_shadow_copies()
        self._refresh_overview()

    # ------------------------------------------------------------------ Page 4: RAM Optimizer
    def _build_ram_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(14)

        hdr = QLabel("Live RAM & Windows Standby Memory Optimizer")
        hdr.setObjectName("PageTitle")
        layout.addWidget(hdr)

        card = QFrame()
        card.setObjectName("Card")
        c_lay = QVBoxLayout(card)
        c_lay.setContentsMargins(18, 16, 18, 16)
        c_lay.setSpacing(10)

        self._ram_big_lbl = QLabel("Reading memory...")
        self._ram_big_lbl.setStyleSheet("font-size: 16px; font-weight: 600;")
        self._ram_bar = QProgressBar()
        self._ram_sub_lbl = QLabel()
        self._ram_sub_lbl.setObjectName("MutedText")

        c_lay.addWidget(self._ram_big_lbl)
        c_lay.addWidget(self._ram_bar)
        c_lay.addWidget(self._ram_sub_lbl)
        layout.addWidget(card)

        self._ram_auto_chk = QCheckBox("Auto-optimize RAM when usage exceeds 85%")
        layout.addWidget(self._ram_auto_chk)

        self._ram_result_banner = QLabel(
            "Trims inactive process working sets and purges the Windows Standby Memory list (when Admin)."
        )
        self._ram_result_banner.setObjectName("BannerInfo")
        layout.addWidget(self._ram_result_banner)

        btn_row = QHBoxLayout()
        self._ram_opt_btn = QPushButton("Optimize RAM & Standby Memory Now")
        self._ram_opt_btn.setObjectName("PrimaryBtn")
        self._ram_opt_btn.clicked.connect(self._on_optimize_ram)
        btn_row.addWidget(self._ram_opt_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)
        layout.addStretch()
        return page

    def _update_ram_meters(self) -> None:
        snap = get_memory_snapshot()
        pct = int(snap.percent_used)
        text = (
            f"Used: {format_bytes(snap.used_bytes)} / {format_bytes(snap.total_bytes)} "
            f"({snap.percent_used:.1f}%) — Available: {format_bytes(snap.available_bytes)}"
        )
        self._ov_ram_bar.setValue(pct)
        self._ov_ram_detail.setText(text)
        self._ram_bar.setValue(pct)
        self._ram_big_lbl.setText(f"Physical Memory Usage: {snap.percent_used:.1f}%")
        self._ram_sub_lbl.setText(text)

        if self._ram_auto_chk.isChecked() and snap.percent_used >= 85.0 and self._ram_opt_btn.isEnabled():
            self._on_optimize_ram()

    def _on_optimize_ram(self) -> None:
        self._ram_opt_btn.setEnabled(False)
        self._ram_result_banner.setText("Optimizing working sets and purging standby memory...")
        worker = MemoryOptimizeWorker()
        worker.finished_opt.connect(self._on_ram_optimized)
        self._workers.append(worker)
        worker.start()

    def _on_ram_optimized(self, res: MemoryOptimizeResult) -> None:
        self._ram_opt_btn.setEnabled(True)
        self._update_ram_meters()
        self._ram_result_banner.setText(
            f"RAM Optimized! Available memory increased by {format_bytes(res.reclaimed_bytes)} "
            f"({res.before.percent_used:.1f}% -> {res.after.percent_used:.1f}%). {res.note}"
        )

    # ------------------------------------------------------------------ Page 5: Exclusions & Logs
    def _build_exclusions_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(12)

        hdr = QLabel("Protected Exclusions & Cleanup History")
        hdr.setObjectName("PageTitle")
        layout.addWidget(hdr)

        exc_row = QHBoxLayout()
        self._exc_list = QListWidget()
        self._exc_list.setMaximumHeight(160)
        exc_row.addWidget(self._exc_list, 1)

        exc_btns = QVBoxLayout()
        add_exc = QPushButton("Add Protected Folder")
        add_exc.setObjectName("SecondaryBtn")
        add_exc.clicked.connect(self._on_add_exclusion)
        rem_exc = QPushButton("Remove Selected")
        rem_exc.setObjectName("SecondaryBtn")
        rem_exc.clicked.connect(self._on_remove_exclusion)
        exc_btns.addWidget(add_exc)
        exc_btns.addWidget(rem_exc)
        exc_btns.addStretch()
        exc_row.addLayout(exc_btns)
        layout.addLayout(exc_row)

        log_hdr = QLabel("Cleanup Activity Log")
        log_hdr.setStyleSheet("font-weight: 600; font-size: 14px; margin-top: 6px;")
        layout.addWidget(log_hdr)

        self._history_table = QTableWidget(0, 5)
        self._history_table.setHorizontalHeaderLabels(["Timestamp", "Action", "Category", "Items", "Space Freed"])
        self._history_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self._history_table.setColumnWidth(0, 150)
        self._history_table.setColumnWidth(1, 140)
        self._history_table.setColumnWidth(3, 70)
        self._history_table.setColumnWidth(4, 110)
        self._history_table.setAlternatingRowColors(True)
        layout.addWidget(self._history_table, 1)
        return page

    def _refresh_exclusions_ui(self) -> None:
        self._exc_list.clear()
        data = load_exclusions()
        for p in data.get("paths", []):
            self._exc_list.addItem(p)

    def _on_add_exclusion(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Folder to Protect")
        if folder:
            data = load_exclusions()
            paths = data.get("paths", [])
            if folder not in paths:
                paths.append(folder)
                save_exclusions(paths, data.get("extensions", []))
                self._refresh_exclusions_ui()

    def _on_remove_exclusion(self) -> None:
        row = self._exc_list.currentRow()
        if row >= 0:
            item = self._exc_list.item(row)
            data = load_exclusions()
            paths = [p for p in data.get("paths", []) if p != item.text()]
            save_exclusions(paths, data.get("extensions", []))
            self._refresh_exclusions_ui()

    def _refresh_history_ui(self) -> None:
        entries = read_activity_log(limit=100)
        self._history_table.setRowCount(len(entries))
        for r, e in enumerate(entries):
            self._history_table.setItem(r, 0, QTableWidgetItem(str(e.get("timestamp", ""))))
            self._history_table.setItem(r, 1, QTableWidgetItem(str(e.get("action", ""))))
            self._history_table.setItem(r, 2, QTableWidgetItem(str(e.get("category", ""))))
            self._history_table.setItem(r, 3, QTableWidgetItem(str(e.get("items_count", 0))))
            self._history_table.setItem(r, 4, QTableWidgetItem(str(e.get("freed_human", "0 B"))))
