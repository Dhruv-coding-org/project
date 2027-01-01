"""Automated tests for WinPulse Cleaner core engine and GUI."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from core.duplicates import scan_duplicates
from core.memory_cleaner import get_memory_snapshot
from core.safety import (
    delete_permanently,
    format_bytes,
    is_protected_file,
    is_protected_path,
    move_to_recycle_bin,
)
from core.shadow_cleaner import list_shadow_copies
from core.temp_cleaner import scan_junk_categories


def test_format_bytes() -> None:
    assert format_bytes(0) == "0 B"
    assert format_bytes(512) == "512 B"
    assert format_bytes(1024) == "1.00 KB"
    assert format_bytes(1024 * 1024 * 5) == "5.00 MB"


def test_protected_paths_and_files() -> None:
    assert is_protected_path(r"C:\Windows\System32\drivers")
    assert is_protected_path(r"C:\Program Files\MyApp")
    assert is_protected_path(r"C:\Users\demo\AppData\Local\Programs\Python")
    assert not is_protected_path(r"C:\Users\demo\Documents\Photos")

    assert is_protected_file(r"C:\Users\demo\Documents\kernel.sys")
    assert is_protected_file(r"C:\Users\demo\Documents\lib.dll")
    assert not is_protected_file(r"C:\Users\demo\Documents\photo.jpg")


def test_move_to_recycle_bin_blocks_protected_path() -> None:
    res = move_to_recycle_bin([r"C:\Windows\System32\notepad.exe"])
    assert len(res.deleted_paths) == 0
    assert len(res.failed) == 1
    assert "protected" in res.failed[0][1].lower()


def test_batched_move_to_recycle_bin(tmp_path: Path) -> None:
    files = []
    for i in range(10):
        f = tmp_path / f"dup_{i}.txt"
        f.write_bytes(b"hello" * 100)
        files.append(str(f))

    progress_events = []
    res = move_to_recycle_bin(files, progress_cb=lambda msg, pct: progress_events.append((msg, pct)))
    assert len(res.deleted_paths) == 10
    assert len(res.failed) == 0
    assert res.freed_bytes == 5000
    assert len(progress_events) >= 2
    for f in files:
        assert not os.path.exists(f)


def test_duplicate_files_and_folders_keep_newest(tmp_path: Path) -> None:
    # Create two identical folders with identical files, plus one unique file and one empty folder
    dir_old = tmp_path / "backup_old"
    dir_new = tmp_path / "backup_new"
    dir_empty = tmp_path / "empty_dir"
    dir_old.mkdir()
    dir_new.mkdir()
    dir_empty.mkdir()

    payload = b"WinPulse exact duplicate content test payload! " * 100
    f_old = dir_old / "report.txt"
    f_new = dir_new / "report.txt"
    f_unique = tmp_path / "unique.txt"

    f_old.write_bytes(payload)
    f_new.write_bytes(payload)
    f_unique.write_bytes(b"completely different content")

    # Explicitly set older mtime on f_old and newer mtime on f_new
    now = time.time()
    os.utime(f_old, (now - 3600, now - 3600))
    os.utime(f_new, (now, now))

    res = scan_duplicates([str(tmp_path)], keep_rule="newest", include_folders=True, include_empty_folders=True)

    # Should detect 1 duplicate file group (f_new kept as original, f_old marked duplicate)
    assert len(res.file_groups) == 1
    fg = res.file_groups[0]
    originals = [e for e in fg.entries if e.is_original]
    dups = [e for e in fg.entries if not e.is_original]
    assert len(originals) == 1
    assert Path(originals[0].path) == f_new
    assert len(dups) == 1
    assert Path(dups[0].path) == f_old

    # Should detect 1 duplicate folder group (dir_new kept, dir_old duplicate)
    assert len(res.folder_groups) == 1
    dg = res.folder_groups[0]
    assert Path([e for e in dg.entries if e.is_original][0].path) == dir_new
    assert Path([e for e in dg.entries if not e.is_original][0].path) == dir_old

    # Should detect empty_dir
    assert str(dir_empty) in res.empty_folders


def test_junk_scan_and_memory_and_shadow_list() -> None:
    cats = scan_junk_categories()
    assert len(cats) == 6
    keys = {c.key for c in cats}
    assert {"temp", "browsers", "dev_apps", "thumbs", "windows_update_wer", "recycle_bin"} == keys

    snap = get_memory_snapshot()
    assert snap.total_bytes > 0
    assert 0.0 <= snap.percent_used <= 100.0

    shadows, storage, err = list_shadow_copies()
    assert isinstance(shadows, list)
    assert isinstance(storage, list)


def test_delete_permanently_and_themes(tmp_path: Path) -> None:
    # Fast permanent delete removes files and blocks protected paths
    f1 = tmp_path / "cache_a.tmp"
    f1.write_bytes(b"abc" * 50)
    res = delete_permanently([str(f1), r"C:\Windows\System32\notepad.exe"])
    assert str(f1) in res.deleted_paths
    assert not f1.exists()
    assert len(res.failed) == 1
    assert "protected" in res.failed[0][1].lower()

    # Verify Light & Dark stylesheets have centered curved buttons
    from ui.styles import get_stylesheet
    light_css = get_stylesheet("light")
    dark_css = get_stylesheet("dark")
    assert "#F9F8F5" in light_css
    assert "#141413" in dark_css
    assert "text-align: center;" in light_css
    assert "border-radius: 18px;" in dark_css


def test_gui_offscreen_smoke(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from ui.main_window import WinPulseMainWindow

    app = QApplication.instance() or QApplication([])
    win = WinPulseMainWindow()
    assert "WinPulse Cleaner" in win.windowTitle()
    # Test theme toggle cycles cleanly without error
    initial = win._theme_mode
    win._on_toggle_theme()
    assert win._theme_mode != initial
    # Restore initial theme mode
    win._theme_mode = initial
    from core.safety import save_settings
    save_settings({**win._settings, "theme_mode": initial})
    win.close()
