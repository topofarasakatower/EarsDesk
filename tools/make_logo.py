"""Generate the EarsDesk logo (PNG + multi-size ICO) with pure Qt + stdlib."""
from __future__ import annotations

import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
ASSETS.mkdir(exist_ok=True)

from PySide6.QtCore import QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtGui import (  # noqa: E402
    QColor,
    QGuiApplication,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)

BARS = (0.20, 0.38, 0.56, 0.68, 0.50, 0.33, 0.19)


def draw_logo(size: int) -> QImage:
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    s = float(size)

    m = s * 0.025
    tile = QRectF(m, m, s - 2 * m, s - 2 * m)
    radius = s * 0.225

    g = QLinearGradient(tile.topLeft(), tile.bottomRight())
    g.setColorAt(0.0, QColor("#EEFFA8"))
    g.setColorAt(0.45, QColor("#CDF566"))
    g.setColorAt(1.0, QColor("#96CE22"))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    p.drawRoundedRect(tile, radius, radius)

    # soft top-left sheen
    sheen = QLinearGradient(tile.topLeft(), tile.bottomLeft())
    sheen.setColorAt(0.0, QColor(255, 255, 255, 46))
    sheen.setColorAt(0.55, QColor(255, 255, 255, 0))
    p.setBrush(sheen)
    p.drawRoundedRect(tile, radius, radius)

    # waveform bars
    n = len(BARS)
    bw = s * 0.063
    gap = s * 0.050
    total = n * bw + (n - 1) * gap
    x = (s - total) / 2
    cy = s * 0.5
    p.setBrush(QColor("#0A0C05"))
    for h in BARS:
        bh = s * h
        r = QRectF(x, cy - bh / 2, bw, bh)
        p.drawRoundedRect(r, bw / 2, bw / 2)
        x += bw + gap

    if size >= 128:
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(10, 12, 5, 60), max(1.0, s * 0.006)))
        p.drawRoundedRect(tile.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
    p.end()
    return img


def write_ico(path: Path, images: dict[int, QImage]):
    sizes = sorted(images)
    blobs = []
    for sz in sizes:
        tmp = ASSETS / f".tmp_{sz}.png"
        images[sz].save(str(tmp), "PNG")
        blobs.append((sz, tmp.read_bytes()))
        tmp.unlink()
    header = struct.pack("<HHH", 0, 1, len(blobs))
    offset = 6 + 16 * len(blobs)
    entries = b""
    data = b""
    for sz, blob in blobs:
        w = 0 if sz >= 256 else sz
        h = 0 if sz >= 256 else sz
        entries += struct.pack("<BBBBHHII", w, h, 0, 0, 1, 32, len(blob), offset)
        data += blob
        offset += len(blob)
    path.write_bytes(header + entries + data)


def main() -> int:
    app = QGuiApplication(sys.argv)
    big = draw_logo(1024)
    big.save(str(ASSETS / "logo.png"), "PNG")
    sizes = (16, 20, 24, 32, 40, 48, 64, 128, 256)
    images = {sz: draw_logo(sz) for sz in sizes}
    write_ico(ASSETS / "earsdesk.ico", images)
    for sz in (256, 48, 32, 16):
        images[sz].save(str(ASSETS / f"logo_{sz}.png"), "PNG")
    print("wrote", ASSETS / "logo.png", "and", ASSETS / "earsdesk.ico")
    app.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

