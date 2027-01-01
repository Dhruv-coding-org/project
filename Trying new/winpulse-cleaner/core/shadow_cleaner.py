"""Windows Volume Shadow Copy (VSS / Restore Points) inspector and safe cleaner."""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .safety import is_admin, log_activity


@dataclass
class ShadowCopyInfo:
    """Represents a single Windows Volume Shadow Copy / Restore Point."""

    shadow_id: str
    volume: str
    install_date: str
    originating_machine: str = ""
    is_latest: bool = False


@dataclass
class ShadowStorageInfo:
    """Shadow copy storage usage summary for a volume."""

    volume: str
    used_text: str
    allocated_text: str
    max_text: str


@dataclass
class ShadowCleanResult:
    """Outcome of trimming older shadow copies while keeping the latest."""

    deleted_count: int
    kept_count: int
    message: str
    success: bool


def list_shadow_copies() -> Tuple[List[ShadowCopyInfo], List[ShadowStorageInfo], Optional[str]]:
    """Query existing Windows Shadow Copies using WMI/CIM (works even without Admin) and vssadmin."""
    shadows: List[ShadowCopyInfo] = []
    storage: List[ShadowStorageInfo] = []
    error_msg: Optional[str] = None

    # Use CIM Win32_ShadowCopy so we get structured JSON with IDs & InstallDate
    ps_cmd = (
        "Get-CimInstance Win32_ShadowCopy | "
        "Select-Object ID, VolumeName, @{N='InstallDate';E={$_.InstallDate.ToString('yyyy-MM-dd HH:mm:ss')}}, OriginatingMachine | "
        "ConvertTo-Json -Compress"
    )
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            timeout=15,
        )
        raw = proc.stdout.strip()
        if raw:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                parsed = [parsed]
            for item in parsed:
                shadows.append(
                    ShadowCopyInfo(
                        shadow_id=str(item.get("ID", "")),
                        volume=str(item.get("VolumeName", "")),
                        install_date=str(item.get("InstallDate", "")),
                        originating_machine=str(item.get("OriginatingMachine", "")),
                    )
                )
    except Exception as exc:
        error_msg = f"Could not query Shadow Copies: {exc}"

    shadows.sort(key=lambda s: s.install_date, reverse=True)
    if shadows:
        shadows[0].is_latest = True
    elif not is_admin() and not error_msg:
        error_msg = "Standard User mode cannot read Windows Restore Points. Click 'Relaunch as Admin (UAC)' to inspect and clean Shadow Copies."

    # Query shadow storage allocation if elevated
    if is_admin():
        try:
            vss_proc = subprocess.run(
                ["vssadmin", "list", "shadowstorage"],
                capture_output=True,
                text=True,
                timeout=15,
            )
            out = vss_proc.stdout
            blocks = out.split("Shadow Copy Storage association")
            for blk in blocks[1:]:
                vol_m = re.search(r"For volume:\s*\(([^)]+)\)", blk)
                used_m = re.search(r"Used Shadow Copy Storage space:\s*(.+)", blk)
                alloc_m = re.search(r"Allocated Shadow Copy Storage space:\s*(.+)", blk)
                max_m = re.search(r"Maximum Shadow Copy Storage space:\s*(.+)", blk)
                if vol_m:
                    storage.append(
                        ShadowStorageInfo(
                            volume=vol_m.group(1).strip(),
                            used_text=used_m.group(1).strip() if used_m else "N/A",
                            allocated_text=alloc_m.group(1).strip() if alloc_m else "N/A",
                            max_text=max_m.group(1).strip() if max_m else "N/A",
                        )
                    )
        except Exception:
            pass

    return shadows, storage, error_msg


def clean_older_shadow_copies_keep_latest() -> ShadowCleanResult:
    """Safely delete older Shadow Copies while strictly preserving the newest Restore Point."""
    if not is_admin():
        return ShadowCleanResult(
            deleted_count=0,
            kept_count=0,
            message="Administrator privileges are required to clean Shadow Copies. Click 'Relaunch as Admin' first.",
            success=False,
        )

    shadows, _, err = list_shadow_copies()
    if err:
        return ShadowCleanResult(deleted_count=0, kept_count=0, message=err, success=False)

    if len(shadows) <= 1:
        return ShadowCleanResult(
            deleted_count=0,
            kept_count=len(shadows),
            message="Only 0 or 1 Shadow Copy exists — nothing older to remove (latest is kept intact).",
            success=True,
        )

    # Sort newest first; index 0 is kept intact, index 1..N are deleted by exact Shadow ID
    older = shadows[1:]
    deleted = 0
    errors: List[str] = []

    for sh in older:
        try:
            proc = subprocess.run(
                ["vssadmin", "delete", "shadows", f"/shadow={sh.shadow_id}", "/quiet"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if proc.returncode == 0:
                deleted += 1
            else:
                msg = (proc.stderr or proc.stdout).strip()
                errors.append(f"{sh.shadow_id}: {msg}")
        except Exception as exc:
            errors.append(f"{sh.shadow_id}: {exc}")

    if deleted > 0:
        log_activity(
            "clean_shadow_copies",
            "Shadow Memory (VSS)",
            deleted,
            0,
            details=f"Kept latest shadow copy from {shadows[0].install_date}",
        )

    if errors and deleted == 0:
        return ShadowCleanResult(
            deleted_count=0,
            kept_count=1,
            message="Failed to remove older shadow copies: " + "; ".join(errors[:3]),
            success=False,
        )

    summary = f"Removed {deleted} older shadow cop{'y' if deleted == 1 else 'ies'} and kept latest ({shadows[0].install_date})."
    if errors:
        summary += f" ({len(errors)} skipped)"
    return ShadowCleanResult(deleted_count=deleted, kept_count=1, message=summary, success=True)
