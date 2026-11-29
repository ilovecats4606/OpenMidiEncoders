"""The app icon, drawn in code: a dark key cap with an encoder ring. `python -m openmidiencoders.gui.icon out.ico`
writes it as an .ico for the installer."""
from __future__ import annotations

import math
import sys

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPen, QPixmap

from . import theme

SIZES = (16, 24, 32, 48, 64, 128, 256)


def render(size: int) -> QImage:
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    s = size / 64.0
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(theme.SURFACE_2))
    p.drawRoundedRect(QRectF(2 * s, 2 * s, 60 * s, 60 * s), 14 * s, 14 * s)
    c = QPointF(32 * s, 32 * s)
    # the ring: a 270 degree arc, like the LED ring of an encoder
    ring = QPen(QColor(theme.ACCENT), max(1.5, 5 * s), Qt.SolidLine, Qt.RoundCap)
    p.setPen(ring)
    r = 19 * s
    p.drawArc(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r), -45 * 16, 270 * 16)
    # the knob and its pointer
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(theme.TEXT))
    k = 11 * s
    p.drawEllipse(c, k, k)
    p.setPen(QPen(QColor(theme.BG), max(1.2, 3 * s), Qt.SolidLine, Qt.RoundCap))
    a = math.radians(-50)
    p.drawLine(c, QPointF(c.x() + math.cos(a) * k * 0.8, c.y() + math.sin(a) * k * 0.8))
    p.end()
    return img


def app_icon() -> QIcon:
    icon = QIcon()
    for n in SIZES:
        icon.addPixmap(QPixmap.fromImage(render(n)))
    return icon


def dot_icon(state: str, size: int = 10) -> QIcon:
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    if state in theme.STATE_COLORS:  # "none": an empty icon that keeps the text aligned
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(theme.STATE_COLORS[state]))
        p.drawEllipse(QRectF(1, 1, size - 2, size - 2))
    p.end()
    return QIcon(QPixmap.fromImage(img))


def write_ico(path: str):
    """A multi-size .ico (PNG entries), for PyInstaller and the installer."""
    import struct

    from PySide6.QtCore import QBuffer, QIODevice

    pngs = []
    for n in SIZES:
        buf = QBuffer()
        buf.open(QIODevice.WriteOnly)
        render(n).save(buf, "PNG")
        pngs.append((n, bytes(buf.data())))
    header = struct.pack("<HHH", 0, 1, len(pngs))
    offset = 6 + 16 * len(pngs)
    entries, data = b"", b""
    for n, png in pngs:
        entries += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(png), offset + len(data))
        data += png
    with open(path, "wb") as f:
        f.write(header + entries + data)


def write_iconset(folder: str):
    """The PNGs of a macOS .iconset (iconutil -c icns turns it into the app's .icns)."""
    import os

    os.makedirs(folder, exist_ok=True)
    for n in (16, 32, 128, 256, 512):
        render(n).save(os.path.join(folder, f"icon_{n}x{n}.png"), "PNG")
        render(2 * n).save(os.path.join(folder, f"icon_{n}x{n}@2x.png"), "PNG")


if __name__ == "__main__":
    from PySide6.QtGui import QGuiApplication

    _app = QGuiApplication(sys.argv)
    out = sys.argv[1] if len(sys.argv) > 1 else "OpenMidiEncoders.ico"
    write_iconset(out) if out.endswith(".iconset") else write_ico(out)
