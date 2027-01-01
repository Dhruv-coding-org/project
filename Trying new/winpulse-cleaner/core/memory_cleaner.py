"""Live Windows RAM & Standby Memory List optimizer."""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes
from dataclasses import dataclass

import psutil

from .safety import format_bytes, is_admin, log_activity

TOKEN_ADJUST_PRIVILEGES = 0x0020
TOKEN_QUERY = 0x0008
SE_PRIVILEGE_ENABLED = 0x00000002
SE_PROFILE_SINGLE_PROCESS_NAME = "SeProfileSingleProcessPrivilege"

SYSTEM_MEMORY_LIST_INFORMATION = 80
MEMORY_PURGE_STANDBY_LIST = 4


class LUID(ctypes.Structure):
    _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]


class LUID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Luid", LUID), ("Attributes", wintypes.DWORD)]


class TOKEN_PRIVILEGES(ctypes.Structure):
    _fields_ = [("PrivilegeCount", wintypes.DWORD), ("Privileges", LUID_AND_ATTRIBUTES * 1)]


@dataclass
class MemorySnapshot:
    """Current system RAM metrics."""

    total_bytes: int
    available_bytes: int
    used_bytes: int
    percent_used: float


@dataclass
class MemoryOptimizeResult:
    """Result of trimming working sets and purging standby memory."""

    before: MemorySnapshot
    after: MemorySnapshot
    trimmed_processes: int
    standby_purged: bool
    reclaimed_bytes: int
    note: str


def get_memory_snapshot() -> MemorySnapshot:
    """Read live RAM statistics via psutil."""
    vm = psutil.virtual_memory()
    return MemorySnapshot(
        total_bytes=int(vm.total),
        available_bytes=int(vm.available),
        used_bytes=int(vm.used),
        percent_used=float(vm.percent),
    )


def _enable_privilege(privilege_name: str) -> bool:
    """Enable a Windows token privilege required for NtSetSystemInformation."""
    if os.name != "nt":
        return False
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    h_token = wintypes.HANDLE()
    h_proc = kernel32.GetCurrentProcess()

    if not advapi32.OpenProcessToken(h_proc, TOKEN_QUERY | TOKEN_ADJUST_PRIVILEGES, ctypes.byref(h_token)):
        return False
    try:
        luid = LUID()
        if not advapi32.LookupPrivilegeValueW(None, privilege_name, ctypes.byref(luid)):
            return False
        tp = TOKEN_PRIVILEGES()
        tp.PrivilegeCount = 1
        tp.Privileges[0].Luid = luid
        tp.Privileges[0].Attributes = SE_PRIVILEGE_ENABLED
        ok = advapi32.AdjustTokenPrivileges(h_token, False, ctypes.byref(tp), ctypes.sizeof(tp), None, None)
        return bool(ok) and ctypes.get_last_error() == 0
    finally:
        kernel32.CloseHandle(h_token)


def _purge_standby_list() -> bool:
    """Purge Windows Standby Memory list via NtSetSystemInformation (requires Admin)."""
    if os.name != "nt" or not is_admin():
        return False
    if not _enable_privilege(SE_PROFILE_SINGLE_PROCESS_NAME):
        return False
    ntdll = ctypes.WinDLL("ntdll", use_last_error=True)
    command = wintypes.DWORD(MEMORY_PURGE_STANDBY_LIST)
    status = ntdll.NtSetSystemInformation(
        SYSTEM_MEMORY_LIST_INFORMATION,
        ctypes.byref(command),
        ctypes.sizeof(command),
    )
    return status == 0


def _trim_working_sets() -> int:
    """Trim process working sets using psapi.EmptyWorkingSet."""
    if os.name != "nt":
        return 0
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    trimmed = 0
    PROCESS_SET_QUOTA = 0x0100
    PROCESS_QUERY_INFORMATION = 0x0400

    for proc in psutil.process_iter(["pid"]):
        pid = proc.info.get("pid")
        if not pid or pid <= 4:
            continue
        h_proc = kernel32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_QUERY_INFORMATION, False, int(pid))
        if h_proc:
            try:
                if psapi.EmptyWorkingSet(h_proc):
                    trimmed += 1
            finally:
                kernel32.CloseHandle(h_proc)
    return trimmed


def optimize_memory() -> MemoryOptimizeResult:
    """Trim process working sets and purge Standby Memory (when elevated)."""
    before = get_memory_snapshot()
    trimmed = _trim_working_sets()
    standby_ok = _purge_standby_list()
    after = get_memory_snapshot()

    reclaimed = max(0, after.available_bytes - before.available_bytes)
    if standby_ok:
        note = f"Trimmed {trimmed} processes and purged Windows Standby Memory list."
    elif is_admin():
        note = f"Trimmed {trimmed} processes (Standby list purge returned non-zero status)."
    else:
        note = f"Trimmed {trimmed} user processes. Run as Admin to also purge System Standby Memory."

    log_activity(
        "optimize_ram",
        "RAM & Standby Memory",
        trimmed,
        reclaimed,
        details=f"Freed {format_bytes(reclaimed)} ({note})",
    )

    return MemoryOptimizeResult(
        before=before,
        after=after,
        trimmed_processes=trimmed,
        standby_purged=standby_ok,
        reclaimed_bytes=reclaimed,
        note=note,
    )
