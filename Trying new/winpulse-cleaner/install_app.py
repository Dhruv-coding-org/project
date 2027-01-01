"""Install WinPulse Cleaner locally: generates multi-res vector icon, launcher, Desktop & Start Menu shortcuts."""

from __future__ import annotations

import os
import struct
import subprocess
from pathlib import Path


def _write_vector_ico(ico_path: Path) -> None:
    """Render a crisp multi-resolution (16..256px) vector icon using PySide6 QPainter."""
    from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt
    from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPen, QPixmap

    app = QGuiApplication.instance() or QGuiApplication([])
    sizes = [16, 24, 32, 48, 64, 128, 256]
    png_blobs: list[tuple[int, bytes]] = []

    for sz in sizes:
        pm = QPixmap(sz, sz)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)

        margin = sz * 0.06
        rect = QRectF(margin, margin, sz - 2 * margin, sz - 2 * margin)
        radius = sz * 0.22

        # Carbon Ink (#1E1E1C) rounded badge with subtle Warm Alabaster border
        p.setPen(QPen(QColor("#3A3834"), max(1.0, sz * 0.03)))
        p.setBrush(QColor("#1E1E1C"))
        p.drawRoundedRect(rect, radius, radius)

        # Inner Terracotta (#B84A28) geometric storage ring arc
        ring_margin = sz * 0.22
        ring_rect = QRectF(ring_margin, ring_margin, sz - 2 * ring_margin, sz - 2 * ring_margin)
        ring_pen = QPen(QColor("#B84A28"), max(1.5, sz * 0.10), Qt.SolidLine, Qt.RoundCap)
        p.setPen(ring_pen)
        p.setBrush(Qt.NoBrush)
        p.drawArc(ring_rect, 35 * 16, 290 * 16)

        # Crisp Warm Alabaster (#F9F8F5) precision pulse / check-sweep inside
        pulse = QPainterPath()
        pulse.moveTo(QPointF(sz * 0.27, sz * 0.52))
        pulse.lineTo(QPointF(sz * 0.41, sz * 0.52))
        pulse.lineTo(QPointF(sz * 0.48, sz * 0.34))
        pulse.lineTo(QPointF(sz * 0.56, sz * 0.66))
        pulse.lineTo(QPointF(sz * 0.63, sz * 0.48))
        pulse.lineTo(QPointF(sz * 0.74, sz * 0.48))
        pulse_pen = QPen(QColor("#F9F8F5"), max(1.4, sz * 0.075), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pulse_pen)
        p.drawPath(pulse)

        p.end()

        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        pm.save(buf, "PNG")
        png_blobs.append((sz, bytes(buf.data())))
        buf.close()

    # Pack multi-image ICO container
    count = len(png_blobs)
    header = struct.pack("<HHH", 0, 1, count)
    offset = 6 + 16 * count
    entries = bytearray()
    payload = bytearray()
    for sz, blob in png_blobs:
        w = 0 if sz >= 256 else sz
        h = 0 if sz >= 256 else sz
        entries.extend(struct.pack("<BBBBHHII", w, h, 0, 0, 1, 32, len(blob), offset))
        payload.extend(blob)
        offset += len(blob)

    ico_path.parent.mkdir(parents=True, exist_ok=True)
    ico_path.write_bytes(header + bytes(entries) + bytes(payload))


def install() -> None:
    app_dir = Path(__file__).resolve().parent
    pythonw = app_dir / ".venv" / "Scripts" / "pythonw.exe"
    if not pythonw.exists():
        raise FileNotFoundError(f"Virtual environment pythonw.exe not found at {pythonw}")

    ico_path = app_dir / "assets" / "winpulse.ico"
    _write_vector_ico(ico_path)

    main_py = app_dir / "main.py"
    bat_path = app_dir / "WinPulseCleaner.bat"
    bat_path.write_text(
        f'@echo off\r\ncd /d "{app_dir}"\r\nstart "" "{pythonw}" "{main_py}"\r\n',
        encoding="utf-8",
    )

    desktop_dir = Path(os.path.join(os.environ["USERPROFILE"], "Desktop"))
    onedrive_desktop = Path(os.path.join(os.environ["USERPROFILE"], "OneDrive", "Desktop"))
    start_menu_dir = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs"

    targets = [start_menu_dir / "WinPulse Cleaner.lnk"]
    if onedrive_desktop.exists():
        targets.append(onedrive_desktop / "WinPulse Cleaner.lnk")
    if desktop_dir.exists():
        targets.append(desktop_dir / "WinPulse Cleaner.lnk")

    ps_lines = ["$ws = New-Object -ComObject WScript.Shell"]
    for lnk in targets:
        lnk.parent.mkdir(parents=True, exist_ok=True)
        ps_lines.append(f'$s = $ws.CreateShortcut("{lnk}")')
        ps_lines.append(f'$s.TargetPath = "{pythonw}"')
        ps_lines.append(f'$s.Arguments = \'"{main_py}"\'')
        ps_lines.append(f'$s.WorkingDirectory = "{app_dir}"')
        ps_lines.append(f'$s.IconLocation = "{ico_path}"')
        ps_lines.append('$s.Description = "WinPulse Cleaner - Duplicate, Temp, Shadow Copy & RAM Optimizer"')
        ps_lines.append("$s.Save()")

    subprocess.run(["powershell", "-NoProfile", "-Command", "\n".join(ps_lines)], check=True)
    print("Installed WinPulse Cleaner shortcuts:")
    for lnk in targets:
        print(f" - {lnk}")


if __name__ == "__main__":
    install()
