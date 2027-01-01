# WinPulse Cleaner — Architecture & Decision Log

## Overview
**WinPulse Cleaner** is a local Windows desktop utility built with **Python 3.13 + PySide6** for safely reclaiming disk storage and optimizing system memory without risking OS stability.

## Key Capabilities & Architecture
- **Core Engine (`./core/`)**:
  - `./core/safety.py`: Enforces protected OS/program paths (`Windows`, `Program Files`, `ProgramData`, `WinSxS`, `AppData\Local\Programs`, `.sys`, `.dll`, etc.), manages user exclusions in `%LOCALAPPDATA%\WinPulseCleaner\exclusions.json`, performs all deletions safely via Windows Recycle Bin (`send2trash`), logs activity to `history.jsonl`, and provides UAC elevation (`ShellExecuteW` `runas`).
  - `./core/duplicates.py`: 3-stage exact duplicate scanner (Size -> 64KB head/tail partial hash -> Full SHA-256) plus bottom-up Merkle-hash duplicate folder & empty folder detection. Defaults to keeping the **newest modified** copy as the original.
  - `./core/temp_cleaner.py`: Dry-run scanner & safe cleaner for `%TEMP%`, `C:\Windows\Temp`, Browser Caches (Chrome, Edge, Brave, Firefox — caches only, preserving passwords/cookies), Windows Update `SoftwareDistribution\Download`, Delivery Optimization, WER/Minidump crash reports, Thumbnail/Icon caches, Developer/App caches (`pip`, `uv`, `npm`, VS Code, Discord, Spotify), and Windows Recycle Bin.
  - `./core/shadow_cleaner.py`: Queries `Win32_ShadowCopy` & `vssadmin list shadowstorage` and safely removes older Volume Shadow Copies while strictly preserving the newest Restore Point.
  - `./core/memory_cleaner.py`: Live RAM telemetry via `psutil`, process working-set trimming via `psapi.EmptyWorkingSet`, and Windows Standby Memory List purging via `NtSetSystemInformation` (`SeProfileSingleProcessPrivilege`).
- **Desktop UI (`./ui/`)**:
  - `./ui/main_window.py`, `./ui/workers.py`, `./ui/styles.py`: Non-blocking `QThread` workers, Dry-Run space previews, per-item **Delete** buttons on every duplicate copy, bulk **Delete All Checked Duplicates (Keep Originals)** action, and live RAM monitoring.
- **Local Installation (`./install_app.py`)**:
  - Generates `./assets/winpulse.ico`, `./WinPulseCleaner.bat`, and installs Desktop & Start Menu `.lnk` shortcuts launching silently via `pythonw.exe`.

## Change History / Decision Log

| Date | Change | Rationale |
| :--- | :--- | :--- |
| 2027-01-01 | Initial build & local installation of WinPulse Cleaner (`PySide6`, `send2trash`, `psutil`) | Built per user specification: exact SHA-256 file & folder duplicate detection keeping newest copy intact, Recycle Bin-first safe deletion, Windows temp/browser/update/dev cache cleaning, VSS shadow copy trimming keeping latest restore point, live RAM & standby memory optimization, and Desktop/Start Menu installation. |
| 2027-01-01 | Performance & UX upgrade: AppData protection, fast folder Merkle pre-filter, capped tree rendering, startup auto-scan & 1-click Overview buttons | Real-drive testing revealed `AppData` & un-filtered folder hashing slowed scans to ~16 min and large trees could lag Qt. Added `AppData`/dev-cache protection (with `scan_root`-aware `is_protected_path`), structural folder pre-filtering (cut full `C:\` scan to 76.85s), capped tree widget rendering while preserving full bulk deletion, and added startup auto-scan + 1-click Overview clean buttons. |
| 2027-01-01 | Batched Recycle Bin deletion, design.md Warm Alabaster/Terracotta stylesheet, and multi-resolution vector icon | Replaced per-file `send2trash` loop with 250-item batched `send2trash` + per-item fallback and live progress signals; refactored `ui/styles.py` to strictly adhere to `.agents/design.md` (Warm Alabaster `#F9F8F5`, Pure Studio `#FFFFFF`, Carbon Ink `#1E1E1C`, Weathered Slate `#6E6A63`, Restrained Terracotta `#B84A28`, zero gradients); rendered 16-256px anti-aliased `.ico` via `QPainter`. |
| 2027-01-01 | Native `SHFileOperationW` deletion (11.6x faster), optional Instant Delete (320x faster), adaptive System/Dark/Light theme with toggle, centered curved buttons & Win32 taskbar icon fix | Profiling showed `send2trash` took 5.47s per 50 files vs 0.47s for native `SHFileOperationW` and 0.017s for direct delete; replaced slow backend, added fast direct delete default for disposable caches + toggle for duplicates, added live Windows `AppsUseLightTheme` detection + `System/Dark/Light` toggle button + `DwmSetWindowAttribute` titlebar sync, centered & pill-rounded every button (`border-radius: 18px`), and enforced `WM_SETICON` + `app.setWindowIcon` + `AppUserModelID` before `QApplication` for reliable taskbar icon display. |
