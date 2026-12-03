"""Custom painted widgets: EQ curve editor, band strip, knobs, meters, nav."""
from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..dsp import DEFAULT_FREQS, GAIN_LIMIT
from . import theme as T


def fmt_freq(f: float) -> str:
    if f >= 1000:
        v = f / 1000.0
        return f"{v:.1f}k".replace(".0k", "k")
    return f"{f:.0f}"


def draw_icon(p: QPainter, kind: str, r: QRectF, col: QColor, weight: float = 1.6):
    p.save()
    pen = QPen(col, weight, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
               Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    cx, cy = r.center().x(), r.center().y()
    s = min(r.width(), r.height())
    if kind == "eq":
        for i, h in enumerate((0.45, 0.8, 0.6)):
            x = cx + (i - 1) * s * 0.26
            p.drawLine(QPointF(x, cy + s * 0.32), QPointF(x, cy - s * 0.32 * (h * 1.4)))
    elif kind == "apps":
        d = s * 0.3
        for gx in (-1, 1):
            for gy in (-1, 1):
                p.drawRoundedRect(
                    QRectF(cx + gx * d - d * 0.38, cy + gy * d - d * 0.38, d * 0.76, d * 0.76),
                    2.5, 2.5,
                )
    elif kind == "gear":
        p.drawEllipse(QPointF(cx, cy), s * 0.24, s * 0.24)
        p.setBrush(col)
        p.drawEllipse(QPointF(cx, cy), s * 0.075, s * 0.075)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(col, max(1.8, weight + 0.6), Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.RoundCap))
        for i in range(8):
            a = i * math.pi / 4
            p.drawLine(
                QPointF(cx + math.cos(a) * s * 0.25, cy + math.sin(a) * s * 0.25),
                QPointF(cx + math.cos(a) * s * 0.37, cy + math.sin(a) * s * 0.37),
            )
    elif kind == "power":
        p.drawArc(QRectF(cx - s * 0.3, cy - s * 0.3, s * 0.6, s * 0.6),
                  int(120 * 16), int(300 * 16))
        p.drawLine(QPointF(cx, cy - s * 0.38), QPointF(cx, cy - s * 0.05))
    elif kind == "play":
        path = QPainterPath()
        path.moveTo(cx - s * 0.16, cy - s * 0.24)
        path.lineTo(cx + s * 0.26, cy)
        path.lineTo(cx - s * 0.16, cy + s * 0.24)
        path.closeSubpath()
        p.setBrush(col)
        p.drawPath(path)
    elif kind == "stop":
        p.setBrush(col)
        p.drawRoundedRect(QRectF(cx - s * 0.2, cy - s * 0.2, s * 0.4, s * 0.4), 3, 3)
    p.restore()


class Card(QFrame):
    def __init__(self, title: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(16, 13, 16, 14)
        self.v.setSpacing(10)
        self.header = QHBoxLayout()
        self.header.setSpacing(8)
        self.title = QLabel(title.upper())
        self.title.setObjectName("CardTitle")
        self.header.addWidget(self.title)
        self.header.addStretch(1)
        if title:
            self.v.addLayout(self.header)

    def add(self, w):
        self.v.addWidget(w)
        return w

    def add_header_widget(self, w):
        self.header.addWidget(w)
        return w


class NavButton(QAbstractButton):
    def __init__(self, kind: str, text: str, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.setText(text)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(64, 62)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        on = self.isChecked()
        hover = self.underMouse()
        if on:
            p.setBrush(T.color(T.SURFACE2))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(r.adjusted(6, 5, -6, -5), 12, 12)
        col = T.color(T.ACCENT if on else (T.TEXT if hover else T.DIM))
        draw_icon(p, self.kind, QRectF(r.center().x() - 11, 11, 22, 22), col, 1.7)
        f = T.font(10, 600 if on else 400)
        p.setFont(f)
        p.setPen(col)
        p.drawText(QRectF(0, 37, r.width(), 18), Qt.AlignmentFlag.AlignCenter, self.text())
        if on:
            p.setBrush(T.color(T.ACCENT))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRectF(0, 20, 3, 22), 1.5, 1.5)


class EqGraph(QWidget):
    changed = Signal()

    def __init__(self, dsp, parent=None):
        super().__init__(parent)
        self.dsp = dsp
        self._hover = -1
        self._drag = -1
        self._spec = np.full(64, -90.0)
        self.setMinimumSize(380, 250)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)

    # ---- coordinates
    def _rect(self) -> QRectF:
        return QRectF(44, 16, max(20, self.width() - 58), max(20, self.height() - 44))

    def _f2x(self, f: float) -> float:
        r = self._rect()
        return r.left() + math.log10(max(f, 20.0) / 20.0) / 3.0 * r.width()

    def _x2f(self, x: float) -> float:
        r = self._rect()
        t = (x - r.left()) / max(1.0, r.width())
        return 20.0 * (10.0 ** (max(0.0, min(1.0, t)) * 3.0))

    def _g2y(self, g: float) -> float:
        r = self._rect()
        return r.top() + (GAIN_LIMIT - g) / (2 * GAIN_LIMIT) * r.height()

    def _y2g(self, y: float) -> float:
        r = self._rect()
        t = (y - r.top()) / max(1.0, r.height())
        return GAIN_LIMIT - max(0.0, min(1.0, t)) * 2 * GAIN_LIMIT

    def set_spectrum(self, spec):
        self._spec = np.asarray(spec, dtype=float)
        self.update()

    # ---- painting
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        full = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        grad = QLinearGradient(0, 0, 0, full.height())
        grad.setColorAt(0, T.color("#0A0D14"))
        grad.setColorAt(1, T.color("#080A10"))
        p.setBrush(grad)
        p.setPen(QPen(T.color(T.STROKE), 1))
        p.drawRoundedRect(full, 13, 13)

        r = self._rect()
        snap = self.dsp.snapshot()
        freqs = snap["freqs"]
        gains = snap["gains"]

        # spectrum
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(r.adjusted(-1, -1, 1, 1), 8, 8)
        p.setClipPath(clip)
        n = len(self._spec)
        path = QPainterPath()
        path.moveTo(r.left(), r.bottom())
        for i in range(n):
            f = 24.0 * (19000.0 / 24.0) ** (i / max(1, n - 1))
            db = max(-78.0, min(0.0, self._spec[i]))
            y = r.bottom() - (db + 78.0) / 78.0 * r.height() * 0.92
            x = self._f2x(f)
            if i == 0:
                path.lineTo(x, y)
            else:
                path.lineTo(x, y)
        path.lineTo(r.right(), r.bottom())
        path.closeSubpath()
        sg = QLinearGradient(0, r.top(), 0, r.bottom())
        sg.setColorAt(0, T.color(T.ACCENT2, 78))
        sg.setColorAt(1, T.color(T.ACCENT2, 6))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(sg)
        p.drawPath(path)
        p.restore()

        # grid
        grid_freqs = [20, 30, 40, 50, 60, 80, 100, 120, 160, 200, 300, 400, 600, 800,
                      1000, 1500, 2000, 3000, 4000, 6000, 8000, 10000, 15000, 20000]
        for f in grid_freqs:
            x = self._f2x(f)
            major = f in (20, 100, 1000, 10000, 20000)
            p.setPen(QPen(T.color(T.STROKE if major else "#141A26"), 1))
            p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
        label_freqs = [30, 60, 100, 200, 500, 1000, 2000, 5000, 10000, 20000]
        p.setFont(T.font(10))
        for f in label_freqs:
            x = self._f2x(f)
            p.setPen(T.color(T.MUTED))
            p.drawText(QRectF(x - 24, r.bottom() + 6, 48, 16),
                       Qt.AlignmentFlag.AlignCenter, fmt_freq(f))

        for g in (-18, -12, -6, 0, 6, 12, 18):
            y = self._g2y(g)
            p.setPen(QPen(T.color("#202838" if g == 0 else "#141A26"), 1))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            p.setPen(T.color(T.MUTED))
            p.setFont(T.font(10))
            txt = f"{g:+d}" if g else "0"
            p.drawText(QRectF(0, y - 8, 38, 16),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, txt)

        # curve
        xs = np.geomspace(20, 20000, 320)
        db = self.dsp.magnitude_db(xs)
        path = QPainterPath()
        pts = [(self._f2x(f), self._g2y(float(v))) for f, v in zip(xs, db)]
        path.moveTo(pts[0][0], pts[0][1])
        for x, y in pts[1:]:
            path.lineTo(x, y)
        fill = QPainterPath(path)
        fill.lineTo(pts[-1][0], self._g2y(0))
        fill.lineTo(pts[0][0], self._g2y(0))
        fill.closeSubpath()
        fg = QLinearGradient(0, r.top(), 0, r.bottom())
        fg.setColorAt(0, T.color(T.ACCENT, 52))
        fg.setColorAt(0.5, T.color(T.ACCENT, 16))
        fg.setColorAt(1, T.color(T.ACCENT, 6))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fg)
        p.drawPath(fill)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(T.color(T.ACCENT, 40), 7, Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(path)
        p.setPen(QPen(T.color(T.ACCENT), 2.0, Qt.PenStyle.SolidLine,
                      Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPath(path)

        # nodes
        for i in range(11):
            x, y = self._f2x(freqs[i]), self._g2y(gains[i])
            active = i in (self._hover, self._drag)
            rad = 7.5 if active else 5.2
            macro = i < 2
            base = T.color(T.ACCENT2 if macro else T.ACCENT)
            if macro:
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(T.color(T.ACCENT2, 120), 1.2))
                p.drawEllipse(QPointF(x, y), rad + 4, rad + 4)
            p.setBrush(base)
            p.setPen(QPen(T.color("#0A0C10"), 2))
            p.drawEllipse(QPointF(x, y), rad, rad)
            if active:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(T.rgba(base, 40))
                p.drawEllipse(QPointF(x, y), rad + 9, rad + 9)

        # hover readout
        if self._hover >= 0 or self._drag >= 0:
            i = self._drag if self._drag >= 0 else self._hover
            txt = f"{fmt_freq(freqs[i])} Hz   {gains[i]:+.1f} dB"
            f = T.font(11, 600)
            p.setFont(f)
            fm = QFontMetrics(f)
            w = fm.horizontalAdvance(txt) + 18
            x, y = self._f2x(freqs[i]), self._g2y(gains[i])
            box = QRectF(min(max(4, x - w / 2), self.width() - w - 4), max(4, y - 34), w, 22)
            p.setBrush(T.color(T.SURFACE3, 240))
            p.setPen(QPen(T.color(T.STROKE2), 1))
            p.drawRoundedRect(box, 6, 6)
            p.setPen(T.color(T.TEXT))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, txt)

    # ---- interaction
    def _node_at(self, pos: QPointF) -> int:
        snap = self.dsp.snapshot()
        best, bd = -1, 20.0
        for i in range(11):
            dx = self._f2x(snap["freqs"][i]) - pos.x()
            dy = self._g2y(snap["gains"][i]) - pos.y()
            d = math.hypot(dx, dy)
            if d < bd:
                best, bd = i, d
        return best

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            i = self._node_at(e.position())
            self._drag = i
            self._hover = i
            if i >= 0:
                self.setCursor(Qt.CursorShape.SizeVerCursor)
            self.update()

    def mouseMoveEvent(self, e):
        if self._drag >= 0:
            i = self._drag
            g = self._y2g(e.position().y())
            if i >= 2:
                self.dsp.set_band(i, g, self._x2f(e.position().x()))
            else:
                self.dsp.set_band(i, g)
            self.changed.emit()
            self.update()
        else:
            h = self._node_at(e.position())
            if h != self._hover:
                self._hover = h
                self.setCursor(Qt.CursorShape.SizeVerCursor if h >= 0
                               else Qt.CursorShape.CrossCursor)
                self.update()

    def mouseReleaseEvent(self, e):
        self._drag = -1
        self.update()

    def leaveEvent(self, e):
        self._hover = -1
        self.update()

    def mouseDoubleClickEvent(self, e):
        i = self._node_at(e.position())
        if i >= 0:
            self.dsp.set_band(i, 0.0, DEFAULT_FREQS[i] if i >= 2 else None)
            self.changed.emit()
            self.update()

    def wheelEvent(self, e):
        i = self._node_at(e.position())
        if i >= 0:
            g = self.dsp.gains()[i] + (0.5 if e.angleDelta().y() > 0 else -0.5)
            self.dsp.set_band(i, g)
            self.changed.emit()
            self.update()


class BandStrip(QWidget):
    changed = Signal()

    def __init__(self, dsp, parent=None):
        super().__init__(parent)
        self.dsp = dsp
        self._drag = -1
        self._hover = -1
        self.setFixedHeight(104)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.SizeVerCursor)

    def _cols(self):
        w = self.width() / 11.0
        return [(i * w, w) for i in range(11)]

    def _col_at(self, x: float) -> int:
        return max(0, min(10, int(x / max(1.0, self.width() / 11.0))))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        snap = self.dsp.snapshot()
        top, bottom = 18, self.height() - 22
        mid = (top + bottom) / 2
        for i, (x, w) in enumerate(self._cols()):
            cx = x + w / 2
            gain = snap["gains"][i]
            macro = i < 2
            col = T.color(T.ACCENT2 if macro else T.ACCENT)
            active = i in (self._hover, self._drag) or abs(gain) > 0.05
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(T.color(T.STROKE if not active else "#232C3D"))
            p.drawRoundedRect(QRectF(cx - 1.5, top, 3, bottom - top), 1.5, 1.5)
            y = mid - gain / GAIN_LIMIT * (bottom - top) / 2
            p.setBrush(T.rgba(col, 200 if active else 60))
            p.drawRoundedRect(QRectF(cx - 1.5, min(mid, y), 3, abs(y - mid)), 1.5, 1.5)
            p.setBrush(col if active else T.color(T.MUTED))
            p.drawRoundedRect(QRectF(cx - 11, y - 3.5, 22, 7), 3.5, 3.5)
            f = T.font(10)
            p.setFont(f)
            p.setPen(T.color(T.DIM))
            p.drawText(QRectF(x, 0, w, 14), Qt.AlignmentFlag.AlignCenter,
                       "SUB" if i == 1 else ("BASS" if i == 0 else fmt_freq(snap["freqs"][i])))
            p.setFont(T.font(10, 600))
            p.setPen(T.color(T.ACCENT2 if macro else T.ACCENT) if active else T.color(T.MUTED))
            p.drawText(QRectF(x, self.height() - 18, w, 16), Qt.AlignmentFlag.AlignCenter,
                       f"{gain:+.1f}" if abs(gain) >= 0.05 else "0")

    def _apply(self, pos):
        i = self._col_at(pos.x())
        top, bottom = 18, self.height() - 22
        t = (pos.y() - top) / max(1.0, bottom - top)
        gain = GAIN_LIMIT - max(0.0, min(1.0, t)) * 2 * GAIN_LIMIT
        self.dsp.set_band(i, gain)
        self._drag = i
        self.changed.emit()
        self.update()

    def mousePressEvent(self, e):
        self._apply(e.position())

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.MouseButton.LeftButton:
            self._apply(e.position())
        else:
            self._hover = self._col_at(e.position().x())
            self.update()

    def mouseReleaseEvent(self, e):
        self._drag = -1
        self.update()

    def leaveEvent(self, e):
        self._hover = -1
        self.update()

    def mouseDoubleClickEvent(self, e):
        i = self._col_at(e.position().x())
        self.dsp.set_band(i, 0.0, DEFAULT_FREQS[i] if i >= 2 else None)
        self.changed.emit()
        self.update()


class Knob(QWidget):
    valueChanged = Signal(float)

    def __init__(self, label: str, minv: float = 0.0, maxv: float = 18.0,
                 value: float = 0.0, suffix: str = "dB", accent: str = T.ACCENT):
        super().__init__()
        self.label = label
        self.minv, self.maxv = minv, maxv
        self.value = value
        self.suffix = suffix
        self.accent = accent
        self._drag_y = None
        self._start = value
        self.setFixedSize(86, 112)
        self.setCursor(Qt.CursorShape.SizeVerCursor)

    def set_value(self, v: float, emit: bool = False):
        v = max(self.minv, min(self.maxv, v))
        if abs(v - self.value) > 1e-6:
            self.value = v
            self.update()
            if emit:
                self.valueChanged.emit(v)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        d = 72.0
        rect = QRectF((self.width() - d) / 2, 2, d, d)
        frac = (self.value - self.minv) / (self.maxv - self.minv)
        start = 225 * 16
        span = -270 * 16
        p.setPen(QPen(T.color(T.STROKE2), 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(rect.adjusted(5, 5, -5, -5), start, span)
        if frac > 0.001:
            p.setPen(QPen(T.color(self.accent), 5, Qt.PenStyle.SolidLine,
                          Qt.PenCapStyle.RoundCap))
            p.drawArc(rect.adjusted(5, 5, -5, -5), start, int(span * frac))
        ang = math.radians(225 - 270 * frac)
        cx, cy = rect.center().x(), rect.center().y()
        rr = (d - 10) / 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(T.color(T.TEXT))
        p.drawEllipse(QPointF(cx + math.cos(ang) * rr, cy - math.sin(ang) * rr), 3.2, 3.2)
        p.setFont(T.font(13, 600))
        p.setPen(T.color(T.TEXT))
        p.drawText(QRectF(0, d * 0.5 - 9, self.width(), 20), Qt.AlignmentFlag.AlignCenter,
                   f"{self.value:+.1f}")
        p.setFont(T.font(10))
        p.setPen(T.color(T.MUTED))
        p.drawText(QRectF(0, d + 4, self.width(), 14), Qt.AlignmentFlag.AlignCenter,
                   self.label)
        p.setFont(T.font(9))
        p.setPen(T.color(T.STROKE2))
        p.drawText(QRectF(0, d + 18, self.width(), 12), Qt.AlignmentFlag.AlignCenter,
                   self.suffix)

    def mousePressEvent(self, e):
        self._drag_y = e.position().y()
        self._start = self.value

    def mouseMoveEvent(self, e):
        if self._drag_y is None:
            return
        dy = self._drag_y - e.position().y()
        self.set_value(self._start + dy * (self.maxv - self.minv) / 160.0, emit=True)

    def mouseReleaseEvent(self, e):
        self._drag_y = None

    def mouseDoubleClickEvent(self, e):
        self.set_value(0.0 if self.minv < 0 else self.minv, emit=True)

    def wheelEvent(self, e):
        step = (self.maxv - self.minv) / 36.0
        self.set_value(self.value + (step if e.angleDelta().y() > 0 else -step), emit=True)


class Toggle(QAbstractButton):
    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(30)
        self._label = text
        self.setMinimumWidth(110 if text else 44)

    def sizeHint(self):
        w = 46 if not self._label else 46 + 8 + QFontMetrics(T.font(11)).horizontalAdvance(self._label) + 6
        return QSize(w, 30)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = QRectF(1, 7, 34, 16)
        on = self.isChecked()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(T.color(T.ACCENT if on else T.STROKE2))
        p.drawRoundedRect(track, 8, 8)
        p.setBrush(T.color("#0A0C05") if on else T.color(T.DIM))
        x = track.right() - 7 if on else track.left() + 7
        p.drawEllipse(QPointF(x, track.center().y()), 5.5, 5.5)
        if self._label:
            p.setFont(T.font(11, 500))
            p.setPen(T.color(T.TEXT if on else T.DIM))
            p.drawText(QRectF(43, 0, self.width() - 43, self.height()),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                       self._label)


class LevelMeter(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._level = 0.0
        self._peak = 0.0
        self.setFixedHeight(6)

    def set_level(self, v: float):
        v = max(0.0, min(1.0, v))
        self._level = max(v, self._level * 0.82)
        self._peak = max(self._level, self._peak - 0.012)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(T.color("#171D29"))
        p.drawRoundedRect(r, 3, 3)
        if self._level > 0.002:
            g = QLinearGradient(0, 0, r.width(), 0)
            g.setColorAt(0, T.color(T.ACCENT))
            g.setColorAt(0.72, T.color(T.ACCENT))
            g.setColorAt(0.9, T.color(T.WARN))
            g.setColorAt(1, T.color(T.DANGER))
            p.setBrush(g)
            p.drawRoundedRect(QRectF(0, 0, r.width() * self._level, r.height()), 3, 3)
        if self._peak > 0.01:
            x = r.width() * min(1.0, self._peak)
            p.setBrush(T.color(T.TEXT, 170))
            p.drawRect(QRectF(max(0, x - 1.5), 0, 2, r.height()))


class Segmented(QWidget):
    changed = Signal(int)

    def __init__(self, options: list[str], parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(3)
        self.buttons = []
        for opt in options:
            b = QPushButton(opt)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(
                "QPushButton { background: transparent; border: none; border-radius: 7px;"
                f" padding: 5px 0; color: {T.DIM}; font-size: 11px; font-weight: 600;"
                " letter-spacing: 0.6px; }"
                f"QPushButton:hover {{ color: {T.TEXT}; }}"
                f"QPushButton:checked {{ background: {T.SURFACE3}; color: {T.ACCENT}; }}"
            )
            b.clicked.connect(lambda _=False, btn=b: self._select(btn))
            lay.addWidget(b)
            self.buttons.append(b)
        self.buttons[0].setChecked(True)
        self.setStyleSheet(f"background: {T.BG2}; border: 1px solid {T.STROKE};"
                           " border-radius: 10px;")
        self.setFixedHeight(38)

    def _select(self, btn):
        for b in self.buttons:
            b.setChecked(b is btn)
        self.changed.emit(self.index())

    def index(self) -> int:
        for i, b in enumerate(self.buttons):
            if b.isChecked():
                return i
        return 0

    def set_index(self, i: int):
        for j, b in enumerate(self.buttons):
            b.setChecked(i == j)


class Dot(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._col = T.MUTED
        self.setFixedSize(8, 8)

    def set_color(self, c: str):
        self._col = c
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(T.color(self._col, 60))
        p.drawEllipse(QRectF(0, 0, 8, 8))
        p.setBrush(T.color(self._col))
        p.drawEllipse(QRectF(2, 2, 4, 4))
