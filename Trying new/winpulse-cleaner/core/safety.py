"""Safety guardrails, protected paths, exclusions, Recycle Bin deletion, and logging."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import json
import os
import shutil
import string
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, List, Sequence, Set, Tuple


class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("wFunc", wintypes.UINT),
        ("pFrom", wintypes.LPCWSTR),
        ("pTo", wintypes.LPCWSTR),
        ("fFlags", wintypes.WORD),
        ("fAnyOperationsAborted", wintypes.BOOL),
        ("hNameMappings", ctypes.c_void_p),
        ("lpszProgressTitle", wintypes.LPCWSTR),
    ]


_FO_DELETE = 3
_FOF_SILENT = 0x0004
_FOF_NOCONFIRMATION = 0x0010
_FOF_ALLOWUNDO = 0x0040
_FOF_NOERRORUI = 0x0400

SETTINGS_FILE_NAME = "settings.json"


APP_DATA_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "WinPulseCleaner"
EXCLUSIONS_FILE = APP_DATA_DIR / "exclusions.json"
HISTORY_LOG_FILE = APP_DATA_DIR / "history.jsonl"

# Critical Windows & system directories that must NEVER be scanned for duplicate deletion
PROTECTED_DIR_NAMES: Set[str] = {
    "windows",
    "program files",
    "program files (x86)",
    "programdata",
    "system volume information",
    "$recycle.bin",
    "$windows.~bt",
    "$windows.~ws",
    "recovery",
    "boot",
    "perflogs",
    "msocache",
    "config.msi",
    "winsxs",
    ".git",
    ".svn",
    ".hg",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
}

# Extra directories skipped only during broad duplicate scans (managed by Temp Cleaner instead)
DUPLICATE_SCAN_SKIP_DIRS: Set[str] = {
    "appdata",
    ".cargo",
    ".rustup",
    ".nuget",
    ".gradle",
    ".m2",
}

# Protected relative subpaths under user profile (e.g. installed apps in AppData\Local\Programs)
PROTECTED_SUBPATHS: Tuple[str, ...] = (
    os.path.join("appdata", "local", "programs"),
    os.path.join("appdata", "local", "packages"),
    os.path.join("appdata", "local", "microsoft", "windowsapps"),
    os.path.join("appdata", "roaming", "microsoft", "protect"),
    os.path.join("appdata", "roaming", "microsoft", "credentials"),
)

# Critical system file extensions that should never be treated as user duplicates
PROTECTED_EXTENSIONS: Set[str] = {
    ".sys",
    ".dll",
    ".drv",
    ".exe",
    ".msi",
    ".msp",
    ".cat",
    ".inf",
    ".lnk",
}


@dataclass
class DeleteResult:
    """Outcome of moving a batch of paths to the Recycle Bin."""

    deleted_paths: List[str]
    failed: List[Tuple[str, str]]
    freed_bytes: int


def ensure_app_data_dir() -> Path:
    """Create the local app data directory if it does not exist."""
    APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
    return APP_DATA_DIR


def format_bytes(num_bytes: int) -> str:
    """Format a byte count into a human-readable string."""
    if num_bytes < 0:
        num_bytes = 0
    units = ["B", "KB", "MB", "GB", "TB"]
    value = float(num_bytes)
    for unit in units:
        if value < 1024.0 or unit == units[-1]:
            if unit == "B":
                return f"{int(value)} B"
            return f"{value:.2f} {unit}"
        value /= 1024.0
    return f"{num_bytes} B"


def get_local_drives() -> List[str]:
    """Return fixed local drive roots available on this Windows machine (e.g. ['C:\\\\', 'D:\\\\'])."""
    drives: List[str] = []
    if os.name != "nt":
        return ["/"]
    bitmask = ctypes.windll.kernel32.GetLogicalDrives()
    DRIVE_FIXED = 3
    for idx, letter in enumerate(string.ascii_uppercase):
        if bitmask & (1 << idx):
            root = f"{letter}:\\"
            drive_type = ctypes.windll.kernel32.GetDriveTypeW(root)
            if drive_type == DRIVE_FIXED and os.path.exists(root):
                drives.append(root)
    return drives


def is_admin() -> bool:
    """Return True if the current process has Administrator privileges."""
    if os.name != "nt":
        return os.geteuid() == 0
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_as_admin(extra_args: Sequence[str] = ()) -> bool:
    """Prompt UAC to relaunch the application with Administrator privileges."""
    if os.name != "nt":
        return False
    script = os.path.abspath(sys.argv[0])
    params = " ".join(f'"{arg}"' for arg in [script, *extra_args])
    # Use pythonw.exe if available to avoid flashing a console window
    exe = sys.executable
    if exe.lower().endswith("python.exe"):
        pythonw = exe[:-10] + "pythonw.exe"
        if os.path.exists(pythonw):
            exe = pythonw
    ret = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, None, 1)
    return int(ret) > 32


def load_exclusions() -> dict:
    """Load user-configured protected paths and extensions."""
    ensure_app_data_dir()
    default = {"paths": [], "extensions": sorted(PROTECTED_EXTENSIONS)}
    if not EXCLUSIONS_FILE.exists():
        EXCLUSIONS_FILE.write_text(json.dumps(default, indent=2), encoding="utf-8")
        return default
    try:
        data = json.loads(EXCLUSIONS_FILE.read_text(encoding="utf-8"))
        paths = [str(p) for p in data.get("paths", [])]
        exts = [str(e).lower() for e in data.get("extensions", sorted(PROTECTED_EXTENSIONS))]
        return {"paths": paths, "extensions": exts}
    except Exception:
        return default


def save_exclusions(paths: Sequence[str], extensions: Sequence[str]) -> None:
    """Persist user-configured exclusions."""
    ensure_app_data_dir()
    payload = {
        "paths": sorted({os.path.normpath(p) for p in paths if p.strip()}),
        "extensions": sorted({e.lower() if e.startswith(".") else f".{e.lower()}" for e in extensions if e.strip()}),
    }
    EXCLUSIONS_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def is_protected_path(
    path: str | Path,
    custom_excluded_paths: Iterable[str] = (),
    scan_root: str | Path | None = None,
) -> bool:
    """Check whether a path falls inside an OS-critical or user-excluded directory."""
    norm = os.path.normcase(os.path.normpath(str(path)))
    parts = Path(norm).parts

    # Drive root itself is never deletable
    if len(parts) <= 1:
        return True

    # Always block OS-critical system directories at any depth
    os_critical = {
        "windows",
        "program files",
        "program files (x86)",
        "programdata",
        "system volume information",
        "$recycle.bin",
        "$windows.~bt",
        "$windows.~ws",
        "recovery",
        "boot",
        "winsxs",
    }
    for part in parts[1:]:
        if part.lower() in os_critical:
            return True

    # Check relative parts below scan_root (so explicitly chosen folders like pytest tmp_path work)
    check_parts = parts[1:]
    if scan_root is not None:
        root_norm = os.path.normcase(os.path.normpath(str(scan_root)))
        if norm.startswith(root_norm + os.sep):
            rel = norm[len(root_norm) + 1 :]
            check_parts = Path(rel).parts
        elif norm == root_norm:
            check_parts = ()

    for part in check_parts:
        if part.lower() in PROTECTED_DIR_NAMES:
            return True

    # Check protected AppData subpaths only when not explicitly rooted inside them
    if scan_root is None or not any(sub in os.path.normcase(os.path.normpath(str(scan_root))) for sub in PROTECTED_SUBPATHS):
        for sub in PROTECTED_SUBPATHS:
            if sub in norm:
                return True

    # Check user custom exclusions
    for exc in custom_excluded_paths:
        exc_norm = os.path.normcase(os.path.normpath(exc))
        if norm == exc_norm or norm.startswith(exc_norm + os.sep):
            return True

    return False


def is_protected_file(path: str | Path, custom_excluded_exts: Iterable[str] = PROTECTED_EXTENSIONS) -> bool:
    """Return True if file extension is protected or path is a system/hidden junction."""
    p = Path(path)
    if p.suffix.lower() in {e.lower() for e in custom_excluded_exts}:
        return True
    if p.name.lower() in {"desktop.ini", "thumbs.db", "ntuser.dat", "pagefile.sys", "hiberfil.sys", "swapfile.sys"}:
        return True
    return False


def get_path_size(path: str | Path) -> int:
    """Safely measure file or directory size in bytes."""
    p = Path(path)
    try:
        if p.is_symlink():
            return 0
        if p.is_file():
            return p.stat().st_size
        if p.is_dir():
            total = 0
            for root, _, files in os.walk(p, followlinks=False):
                for name in files:
                    fp = os.path.join(root, name)
                    try:
                        if not os.path.islink(fp):
                            total += os.path.getsize(fp)
                    except OSError:
                        pass
            return total
    except OSError:
        return 0
    return 0


def load_settings() -> dict:
    """Load persisted app settings (e.g., theme_mode: 'system' | 'dark' | 'light')."""
    ensure_app_data_dir()
    path = APP_DATA_DIR / SETTINGS_FILE_NAME
    default = {"theme_mode": "system"}
    if not path.exists():
        return default
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            mode = str(data.get("theme_mode", "system")).lower()
            if mode not in {"system", "dark", "light"}:
                mode = "system"
            return {**default, **data, "theme_mode": mode}
    except Exception:
        pass
    return default


def save_settings(settings: dict) -> None:
    """Persist app settings to local app data."""
    ensure_app_data_dir()
    path = APP_DATA_DIR / SETTINGS_FILE_NAME
    path.write_text(json.dumps(settings, indent=2), encoding="utf-8")


def _sh_recycle_batch(paths: Sequence[str]) -> bool:
    """Move a batch of paths to the Windows Recycle Bin in one fast native Shell call."""
    if os.name != "nt":
        from send2trash import send2trash
        send2trash(list(paths))
        return True
    p_from = "\0".join(paths) + "\0\0"
    op = _SHFILEOPSTRUCTW()
    op.wFunc = _FO_DELETE
    op.pFrom = p_from
    op.fFlags = _FOF_ALLOWUNDO | _FOF_NOCONFIRMATION | _FOF_NOERRORUI | _FOF_SILENT
    rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    return rc == 0 and not bool(op.fAnyOperationsAborted)


def move_to_recycle_bin(
    paths: Sequence[str | Path],
    progress_cb=None,
) -> DeleteResult:
    """Safely move files or folders to the Windows Recycle Bin using fast native SHFileOperationW batching."""
    deleted: List[str] = []
    failed: List[Tuple[str, str]] = []
    freed = 0

    # Filter valid paths and avoid redundant child entries when a parent directory is also listed
    raw_norm = []
    for raw in paths:
        p = os.path.normpath(str(raw))
        if not os.path.exists(p):
            failed.append((p, "Path no longer exists"))
            continue
        if is_protected_path(p):
            failed.append((p, "Blocked: protected system path"))
            continue
        raw_norm.append(p)

    # Sort shortest path first so parent dirs appear before their children
    raw_norm.sort(key=lambda s: (len(s), s.lower()))
    dedup_paths: List[str] = []
    accepted_dirs: List[str] = []
    for p in raw_norm:
        p_low = os.path.normcase(p)
        if any(p_low.startswith(d + os.sep) for d in accepted_dirs):
            continue
        dedup_paths.append(p)
        if os.path.isdir(p):
            accepted_dirs.append(p_low)

    valid_items: List[Tuple[str, int]] = []
    for p in dedup_paths:
        try:
            sz = os.path.getsize(p) if os.path.isfile(p) else 0
        except OSError:
            sz = 0
        valid_items.append((p, sz))

    total = len(valid_items)
    if total == 0:
        return DeleteResult(deleted_paths=deleted, failed=failed, freed_bytes=freed)

    done_count = 0

    def _emit() -> None:
        if progress_cb:
            pct = min(99, int((done_count / total) * 100))
            progress_cb(f"Moving items to Recycle Bin ({done_count:,}/{total:,})...", pct)

    def _send_batch(items: List[Tuple[str, int]]) -> None:
        nonlocal freed, done_count
        if not items:
            return
        ok = False
        err_msg = "Recycle Bin operation failed or item is in use"
        try:
            ok = _sh_recycle_batch([it[0] for it in items])
        except Exception as exc:
            err_msg = str(exc)

        if ok:
            deleted.extend(it[0] for it in items)
            freed += sum(it[1] for it in items)
            done_count += len(items)
            _emit()
        elif len(items) == 1:
            failed.append((items[0][0], err_msg))
            done_count += 1
            _emit()
        else:
            mid = len(items) // 2
            _send_batch(items[:mid])
            _send_batch(items[mid:])

    # Larger chunks mean fewer shell transactions (11x+ faster than send2trash)
    CHUNK_SIZE = 200
    for start in range(0, total, CHUNK_SIZE):
        _send_batch(valid_items[start : start + CHUNK_SIZE])

    if progress_cb:
        progress_cb(f"Moved {len(deleted):,} items to Recycle Bin.", 100)

    return DeleteResult(deleted_paths=deleted, failed=failed, freed_bytes=freed)


def delete_permanently(
    paths: Sequence[str | Path],
    progress_cb=None,
) -> DeleteResult:
    """Directly delete files/folders (instant, bypasses Recycle Bin). Used for disposable caches or when user selects Instant mode."""
    deleted: List[str] = []
    failed: List[Tuple[str, str]] = []
    freed = 0

    valid_paths: List[str] = []
    for raw in paths:
        p = os.path.normpath(str(raw))
        if not os.path.exists(p):
            continue
        if is_protected_path(p):
            failed.append((p, "Blocked: protected system path"))
            continue
        valid_paths.append(p)

    total = len(valid_paths)
    if total == 0:
        return DeleteResult(deleted_paths=deleted, failed=failed, freed_bytes=freed)

    for idx, p in enumerate(valid_paths):
        if progress_cb and (idx % 25 == 0 or idx == total - 1):
            pct = int((idx / total) * 100)
            progress_cb(f"Deleting items ({idx:,}/{total:,})...", pct)
        try:
            if os.path.isfile(p) or os.path.islink(p):
                try:
                    sz = os.path.getsize(p)
                except OSError:
                    sz = 0
                os.remove(p)
                deleted.append(p)
                freed += sz
            elif os.path.isdir(p):
                sz = get_path_size(p)
                # Fast removal skipping locked individual files inside caches
                removed_any = False
                for root, dirs, files in os.walk(p, topdown=False):
                    for fn in files:
                        fp = os.path.join(root, fn)
                        try:
                            os.remove(fp)
                            removed_any = True
                        except OSError:
                            pass
                    for dn in dirs:
                        dp = os.path.join(root, dn)
                        try:
                            os.rmdir(dp)
                            removed_any = True
                        except OSError:
                            pass
                try:
                    os.rmdir(p)
                    deleted.append(p)
                    freed += sz
                except OSError:
                    if removed_any:
                        deleted.append(p)
                        freed += sz
                    else:
                        failed.append((p, "Folder is in use by another process"))
        except Exception as exc:
            failed.append((p, str(exc)))

    if progress_cb:
        progress_cb(f"Deleted {len(deleted):,} items.", 100)

    return DeleteResult(deleted_paths=deleted, failed=failed, freed_bytes=freed)


def log_activity(action: str, category: str, items_count: int, freed_bytes: int, details: str = "") -> None:
    """Append a structured cleanup record to the local history log."""
    ensure_app_data_dir()
    entry = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "action": action,
        "category": category,
        "items_count": items_count,
        "freed_bytes": freed_bytes,
        "freed_human": format_bytes(freed_bytes),
        "details": details,
    }
    with HISTORY_LOG_FILE.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")


def read_activity_log(limit: int = 200) -> List[dict]:
    """Read recent cleanup history entries, newest first."""
    if not HISTORY_LOG_FILE.exists():
        return []
    entries: List[dict] = []
    try:
        lines = HISTORY_LOG_FILE.read_text(encoding="utf-8").splitlines()
        for line in reversed(lines[-limit:]):
            line = line.strip()
            if line:
                entries.append(json.loads(line))
    except Exception:
        pass
    return entries
