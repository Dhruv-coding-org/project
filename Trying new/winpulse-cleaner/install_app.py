"""Install WinPulse Cleaner locally: generates icon, silent launcher, Desktop & Start Menu shortcuts."""

from __future__ import annotations

import os
import struct
import subprocess
import zlib
from pathlib import Path


def _write_png_to_ico(ico_path: Path) -> None:
    """Generate a crisp 64x64 blue-slate pulse icon (.ico wrapping PNG) with zero external dependencies."""
    size = 64
    rows = []
    for y in range(size):
        row = bytearray([0])  # filter type 0
        for x in range(size):
            # Rounded square background (#1D4ED8 -> #0F172A border)
            dx = abs(x - 31.5)
            dy = abs(y - 31.5)
            in_box = dx < 28 and dy < 28 and (dx < 22 or dy < 22 or (dx - 22) ** 2 + (dy - 22) ** 2 <= 36)
            if not in_box:
                row.extend((0, 0, 0, 0))
                continue

            # Draw crisp white pulse waveform across center
            pulse_y = 32
            if 10 <= x <= 20:
                pulse_y = 32
            elif 21 <= x <= 26:
                pulse_y = 32 - (x - 20) * 3
            elif 27 <= x <= 35:
                pulse_y = 14 + (x - 26) * 4
            elif 36 <= x <= 42:
                pulse_y = 50 - (x - 35) * 3
            elif 43 <= x <= 53:
                pulse_y = 32

            on_pulse = 10 <= x <= 53 and abs(y - pulse_y) <= 2
            if on_pulse:
                row.extend((248, 250, 252, 255))
            else:
                row.extend((29, 78, 216, 255))
        rows.append(bytes(row))

    raw = b"".join(rows)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )

    # ICO header (1 image) + directory entry
    ico_header = struct.pack("<HHH", 0, 1, 1)
    ico_entry = struct.pack("<BBBBHHII", size, size, 0, 0, 1, 32, len(png_bytes), 22)
    ico_path.parent.mkdir(parents=True, exist_ok=True)
    ico_path.write_bytes(ico_header + ico_entry + png_bytes)


def install() -> None:
    app_dir = Path(__file__).resolve().parent
    pythonw = app_dir / ".venv" / "Scripts" / "pythonw.exe"
    if not pythonw.exists():
        raise FileNotFoundError(f"Virtual environment pythonw.exe not found at {pythonw}")

    ico_path = app_dir / "assets" / "winpulse.ico"
    _write_png_to_ico(ico_path)

    main_py = app_dir / "main.py"
    bat_path = app_dir / "WinPulseCleaner.bat"
    bat_path.write_text(
        f'@echo off\r\ncd /d "{app_dir}"\r\nstart "" "{pythonw}" "{main_py}"\r\n',
        encoding="utf-8",
    )

    # Create Desktop & Start Menu .lnk shortcuts via PowerShell WScript.Shell
    desktop_dir = Path(os.path.join(os.environ["USERPROFILE"], "Desktop"))
    onedrive_desktop = Path(os.path.join(os.environ["USERPROFILE"], "OneDrive", "Desktop"))
    start_menu_dir = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs"

    targets = [start_menu_dir / "WinPulse Cleaner.lnk"]
    if onedrive_desktop.exists():
        targets.append(onedrive_desktop / "WinPulse Cleaner.lnk")
    if desktop_dir.exists():
        targets.append(desktop_dir / "WinPulse Cleaner.lnk")

    ps_lines = ['$ws = New-Object -ComObject WScript.Shell']
    for lnk in targets:
        lnk.parent.mkdir(parents=True, exist_ok=True)
        ps_lines.append(f'$s = $ws.CreateShortcut("{lnk}")')
        ps_lines.append(f'$s.TargetPath = "{pythonw}"')
        ps_lines.append(f'$s.Arguments = \'"{main_py}"\'')
        ps_lines.append(f'$s.WorkingDirectory = "{app_dir}"')
        ps_lines.append(f'$s.IconLocation = "{ico_path}"')
        ps_lines.append('$s.Description = "WinPulse Cleaner - Duplicate, Temp, Shadow Copy & RAM Optimizer"')
        ps_lines.append('$s.Save()')

    subprocess.run(["powershell", "-NoProfile", "-Command", "\n".join(ps_lines)], check=True)
    print("Installed WinPulse Cleaner shortcuts:")
    for lnk in targets:
        print(f" - {lnk}")


if __name__ == "__main__":
    install()
