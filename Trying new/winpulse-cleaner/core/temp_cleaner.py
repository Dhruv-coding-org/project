"""Windows temporary files, caches, Recycle Bin, Update cache, WER, and dev/app cache cleaner."""

from __future__ import annotations

import ctypes
import glob
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from .safety import delete_permanently, get_path_size, is_admin, log_activity, move_to_recycle_bin


class SHQUERYRBINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_ulong),
        ("i64Size", ctypes.c_int64),
        ("i64NumItems", ctypes.c_int64),
    ]


@dataclass
class JunkCategory:
    """Represents a cleanable Windows temp or cache category."""

    key: str
    name: str
    description: str
    requires_admin: bool = False
    is_recycle_bin: bool = False
    paths: List[str] = field(default_factory=list)
    estimated_bytes: int = 0
    item_count: int = 0
    selected: bool = True


@dataclass
class CleanOutcome:
    """Result of cleaning selected junk categories."""

    freed_bytes: int
    deleted_items: int
    skipped_items: int
    errors: List[str]


def _expand_user_paths() -> Dict[str, List[str]]:
    """Build exact Windows temp and cache target paths using environment variables (zero hardcoded usernames)."""
    local_app = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    roaming_app = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    win_dir = Path(os.environ.get("WINDIR", r"C:\Windows"))
    prog_data = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
    user_temp = Path(os.environ.get("TEMP", local_app / "Temp"))

    # 1. Windows & User Temp
    temp_targets = [str(user_temp), str(win_dir / "Temp")]

    # 2. Thumbnail & Icon Caches
    explorer_dir = local_app / "Microsoft" / "Windows" / "Explorer"
    thumb_targets: List[str] = []
    if explorer_dir.exists():
        for pattern in ("thumbcache_*.db", "iconcache_*.db"):
            thumb_targets.extend(glob.glob(str(explorer_dir / pattern)))

    # 3. Browser Caches (ONLY caches, never passwords/bookmarks/cookies)
    browser_targets: List[str] = []
    chromium_roots = [
        local_app / "Google" / "Chrome" / "User Data",
        local_app / "Microsoft" / "Edge" / "User Data",
        local_app / "BraveSoftware" / "Brave-Browser" / "User Data",
    ]
    cache_subfolders = ("Cache", "Code Cache", "GPUCache", "GrShaderCache", "ShaderCache")
    for root in chromium_roots:
        if root.exists():
            for profile in root.iterdir():
                if profile.is_dir() and (profile.name == "Default" or profile.name.startswith("Profile ")):
                    for sub in cache_subfolders:
                        target = profile / sub
                        if target.exists():
                            browser_targets.append(str(target))
    # Firefox cache2
    ff_profiles = local_app / "Mozilla" / "Firefox" / "Profiles"
    if ff_profiles.exists():
        for prof in ff_profiles.iterdir():
            c2 = prof / "cache2" / "entries"
            if c2.exists():
                browser_targets.append(str(c2))

    # 4. Windows Update, Delivery Optimization, WER & Crash Dumps
    sys_cache_targets = [
        str(win_dir / "SoftwareDistribution" / "Download"),
        str(win_dir / "SoftwareDistribution" / "DeliveryOptimization"),
        str(prog_data / "Microsoft" / "Windows" / "WER" / "ReportArchive"),
        str(prog_data / "Microsoft" / "Windows" / "WER" / "ReportQueue"),
        str(prog_data / "Microsoft" / "Windows" / "WER" / "Temp"),
        str(local_app / "Microsoft" / "Windows" / "WER" / "ReportArchive"),
        str(local_app / "Microsoft" / "Windows" / "WER" / "ReportQueue"),
        str(local_app / "CrashDumps"),
        str(win_dir / "Minidump"),
    ]

    # 5. Developer & App Caches
    dev_app_targets = [
        str(local_app / "pip" / "cache"),
        str(local_app / "uv" / "cache"),
        str(local_app / "npm-cache"),
        str(roaming_app / "npm-cache"),
        str(roaming_app / "Code" / "Cache"),
        str(roaming_app / "Code" / "CachedData"),
        str(roaming_app / "Code" / "CachedExtensions"),
        str(roaming_app / "discord" / "Cache"),
        str(roaming_app / "discord" / "Code Cache"),
        str(local_app / "Spotify" / "Storage"),
        str(local_app / "Spotify" / "Data"),
    ]

    return {
        "temp": temp_targets,
        "thumbs": thumb_targets,
        "browsers": browser_targets,
        "windows_update_wer": sys_cache_targets,
        "dev_apps": dev_app_targets,
    }


def query_recycle_bin() -> Tuple[int, int]:
    """Return (total_bytes, item_count) currently in the Windows Recycle Bin."""
    if os.name != "nt":
        return 0, 0
    info = SHQUERYRBINFO()
    info.cbSize = ctypes.sizeof(SHQUERYRBINFO)
    hr = ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info))
    if hr == 0:
        return max(0, int(info.i64Size)), max(0, int(info.i64NumItems))
    return 0, 0


def empty_recycle_bin() -> bool:
    """Safely empty the Windows Recycle Bin with no confirmation/progress/sound flags."""
    if os.name != "nt":
        return False
    SHERB_NOCONFIRMATION = 0x00000001
    SHERB_NOPROGRESSUI = 0x00000002
    SHERB_NOSOUND = 0x00000004
    flags = SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND
    hr = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, flags)
    return hr == 0


def _collect_children(targets: Sequence[str]) -> Tuple[List[str], int, int]:
    """Expand folder targets into immediate cleanable children and calculate total size."""
    cleanable: List[str] = []
    total_bytes = 0
    count = 0
    for t in targets:
        p = Path(t)
        if not p.exists():
            continue
        if p.is_file():
            sz = get_path_size(p)
            cleanable.append(str(p))
            total_bytes += sz
            count += 1
        elif p.is_dir():
            try:
                for child in p.iterdir():
                    cleanable.append(str(child))
                    total_bytes += get_path_size(child)
                    count += 1
            except OSError:
                pass
    return cleanable, total_bytes, count


def scan_junk_categories(progress_cb: Optional[Callable[[str, int], None]] = None) -> List[JunkCategory]:
    """Scan all Windows temp and cache categories in Dry-Run mode (no deletion)."""
    target_map = _expand_user_paths()
    categories = [
        JunkCategory(
            key="temp",
            name="Windows & User Temp Files",
            description="%TEMP% and C:\\Windows\\Temp working files",
        ),
        JunkCategory(
            key="browsers",
            name="Browser Caches (Chrome, Edge, Brave, Firefox)",
            description="Cached web assets only — passwords, cookies & bookmarks stay untouched",
        ),
        JunkCategory(
            key="dev_apps",
            name="Developer & App Caches",
            description="pip, uv, npm, VS Code, Discord, and Spotify caches",
        ),
        JunkCategory(
            key="thumbs",
            name="Thumbnail & Icon Caches",
            description="Windows Explorer thumbnail and icon database caches",
        ),
        JunkCategory(
            key="windows_update_wer",
            name="Windows Update, Delivery Optimization & Error Reports",
            description="SoftwareDistribution downloads, WER crash reports & Minidumps",
            requires_admin=True,
        ),
        JunkCategory(
            key="recycle_bin",
            name="Windows Recycle Bin",
            description="Previously deleted files waiting in the Recycle Bin",
            is_recycle_bin=True,
        ),
    ]

    total = len(categories)
    for idx, cat in enumerate(categories):
        if progress_cb:
            progress_cb(f"Scanning {cat.name}...", int(((idx) / total) * 100))
        if cat.is_recycle_bin:
            sz, cnt = query_recycle_bin()
            cat.estimated_bytes = sz
            cat.item_count = cnt
        else:
            raw_targets = target_map.get(cat.key, [])
            items, sz, cnt = _collect_children(raw_targets)
            cat.paths = items
            cat.estimated_bytes = sz
            cat.item_count = cnt

    if progress_cb:
        progress_cb("Temp & cache scan complete.", 100)
    return categories


def clean_junk_categories(
    categories: Sequence[JunkCategory],
    progress_cb: Optional[Callable[[str, int], None]] = None,
    permanent: bool = True,
) -> CleanOutcome:
    """Safely clean selected junk categories. Defaults to fast direct delete for disposable caches."""
    freed_total = 0
    deleted_total = 0
    skipped_total = 0
    errors: List[str] = []

    selected = [c for c in categories if c.selected]
    total = len(selected) or 1

    for idx, cat in enumerate(selected):
        if progress_cb:
            progress_cb(f"Cleaning {cat.name}...", int((idx / total) * 100))

        if cat.is_recycle_bin:
            sz, cnt = query_recycle_bin()
            if cnt > 0:
                if empty_recycle_bin():
                    freed_total += sz
                    deleted_total += cnt
                    log_activity("clean_recycle_bin", cat.name, cnt, sz)
                else:
                    errors.append("Could not empty Recycle Bin (some items may be in use).")
            continue

        # Handle Windows Update service gracefully if elevated and cleaning SoftwareDistribution
        stopped_wu = False
        if cat.key == "windows_update_wer" and is_admin():
            try:
                subprocess.run(["net", "stop", "wuauserv"], capture_output=True, timeout=15)
                subprocess.run(["net", "stop", "bits"], capture_output=True, timeout=15)
                stopped_wu = True
                # Also clear Delivery Optimization cache via PowerShell cmdlet
                subprocess.run(
                    ["powershell", "-NoProfile", "-Command", "Delete-DeliveryOptimizationCache -Force"],
                    capture_output=True,
                    timeout=20,
                )
            except Exception:
                pass

        if cat.paths:
            if permanent:
                res = delete_permanently(cat.paths, progress_cb=progress_cb)
            else:
                res = move_to_recycle_bin(cat.paths, progress_cb=progress_cb)
            freed_total += res.freed_bytes
            deleted_total += len(res.deleted_paths)
            skipped_total += len(res.failed)
            if res.deleted_paths:
                log_activity("clean_junk", cat.name, len(res.deleted_paths), res.freed_bytes)
            for p, err in res.failed[:5]:
                errors.append(f"{os.path.basename(p)}: {err}")

        if stopped_wu:
            try:
                subprocess.run(["net", "start", "wuauserv"], capture_output=True, timeout=15)
                subprocess.run(["net", "start", "bits"], capture_output=True, timeout=15)
            except Exception:
                pass

    if progress_cb:
        progress_cb("Cleanup complete.", 100)

    return CleanOutcome(
        freed_bytes=freed_total,
        deleted_items=deleted_total,
        skipped_items=skipped_total,
        errors=errors,
    )
