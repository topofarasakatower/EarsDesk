"""Visual identity for EarsDesk: near-black studio, acid lime + violet."""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QFontDatabase

BG = "#07080C"
BG2 = "#0A0C12"
SURFACE = "#0D1017"
SURFACE2 = "#11151F"
SURFACE3 = "#161B27"
STROKE = "#1E2534"
STROKE2 = "#2A3346"
TEXT = "#E9EDF5"
DIM = "#8792A6"
MUTED = "#4E5768"
ACCENT = "#C9F75A"
ACCENT_DIM = "#8FAE3F"
ACCENT2 = "#8B5CF6"
ACCENT2_DIM = "#5B3FA8"
DANGER = "#FF6B6B"
WARN = "#FFB86B"

FONT_FAMILY = "Segoe UI Variable Text"
DISPLAY_FAMILY = "Segoe UI Variable Display"

_AVAILABLE: set[str] | None = None


def _families() -> list[str]:
    global _AVAILABLE
    if _AVAILABLE is None:
        _AVAILABLE = set(QFontDatabase.families())
    wanted = [DISPLAY_FAMILY, FONT_FAMILY, "Segoe UI", "Arial"]
    found = [f for f in wanted if f in _AVAILABLE]
    return found or ["Segoe UI"]


def font(size: int = 10, weight: int = 400, display: bool = False, spacing: float = 0.0) -> QFont:
    f = QFont()
    fams = _families()
    if display and DISPLAY_FAMILY in fams:
        fams = [DISPLAY_FAMILY] + [x for x in fams if x != DISPLAY_FAMILY]
    f.setFamilies(fams)
    f.setPixelSize(size)
    f.setWeight(QFont.Weight(weight))
    if spacing:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    return f


def color(hex_str: str, alpha: int = 255) -> QColor:
    c = QColor(hex_str)
    c.setAlpha(alpha)
    return c


def rgba(c, alpha: int) -> QColor:
    col = QColor(c) if not isinstance(c, QColor) else QColor(c)
    col.setAlpha(alpha)
    return col


STYLESHEET = f"""
* {{ outline: none; }}
QMainWindow, QWidget#Root {{ background: {BG}; }}
QWidget {{ color: {TEXT}; font-family: "Segoe UI Variable Text", "Segoe UI"; font-size: 13px; }}
QLabel {{ background: transparent; }}
QLabel#Title {{ font-size: 21px; font-weight: 600; letter-spacing: 0.2px; }}
QLabel#Subtitle {{ color: {DIM}; font-size: 12px; }}
QLabel#CardTitle {{ font-size: 12px; font-weight: 600; letter-spacing: 1.1px; color: {DIM}; }}
QLabel#Hint {{ color: {MUTED}; font-size: 11px; }}
QLabel#Value {{ color: {ACCENT}; font-size: 12px; font-weight: 600; }}

QFrame#Card {{
    background: {SURFACE};
    border: 1px solid {STROKE};
    border-radius: 16px;
}}
QFrame#Inset {{
    background: {BG2};
    border: 1px solid {STROKE};
    border-radius: 10px;
}}

QComboBox {{
    background: {SURFACE2};
    border: 1px solid {STROKE2};
    border-radius: 9px;
    padding: 7px 12px;
    min-height: 20px;
    color: {TEXT};
}}
QComboBox:hover {{ border-color: {ACCENT_DIM}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{
    background: {SURFACE2};
    border: 1px solid {STROKE2};
    border-radius: 8px;
    padding: 4px;
    selection-background-color: {SURFACE3};
    selection-color: {ACCENT};
    outline: none;
}}

QPushButton {{
    background: {SURFACE2};
    border: 1px solid {STROKE2};
    border-radius: 9px;
    padding: 7px 14px;
    color: {TEXT};
}}
QPushButton:hover {{ background: {SURFACE3}; border-color: {STROKE2}; }}
QPushButton:pressed {{ background: {BG2}; }}
QPushButton#Ghost {{ background: transparent; border: 1px solid {STROKE2}; color: {DIM}; }}
QPushButton#Ghost:hover {{ color: {TEXT}; border-color: {DIM}; }}
QPushButton#Accent {{
    background: {ACCENT}; color: #0A0C05; border: none; font-weight: 600;
}}
QPushButton#Accent:hover {{ background: #D8FF7C; }}
QPushButton#Danger {{ background: transparent; border: 1px solid #4A2A2A; color: {DANGER}; }}
QPushButton#Danger:hover {{ background: #1A0E0E; }}

QListWidget {{
    background: transparent;
    border: none;
    outline: none;
}}
QListWidget::item {{
    background: {SURFACE2};
    border: 1px solid transparent;
    border-radius: 9px;
    padding: 9px 12px;
    margin: 2px 0px;
    color: {TEXT};
}}
QListWidget::item:hover {{ border-color: {STROKE2}; }}
QListWidget::item:selected {{ background: #1B2410; border-color: {ACCENT_DIM}; color: {ACCENT}; }}

QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {STROKE2}; border-radius: 4px; min-height: 28px; }}
QScrollBar::handle:vertical:hover {{ background: {DIM}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0px; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QToolTip {{
    background: {SURFACE3};
    color: {TEXT};
    border: 1px solid {STROKE2};
    border-radius: 6px;
    padding: 5px 8px;
}}
QMenu {{
    background: {SURFACE2};
    border: 1px solid {STROKE2};
    border-radius: 8px;
    padding: 5px;
}}
QMenu::item {{ padding: 6px 18px; border-radius: 5px; }}
QMenu::item:selected {{ background: {SURFACE3}; color: {ACCENT}; }}
QSlider::groove:horizontal {{ height: 4px; background: {STROKE2}; border-radius: 2px; }}
QSlider::handle:horizontal {{
    width: 12px; height: 12px; margin: -5px 0; border-radius: 6px;
    background: {ACCENT};
}}
QSlider::sub-page:horizontal {{ background: {ACCENT_DIM}; border-radius: 2px; }}
QDialog {{ background: {BG}; }}
QLineEdit {{
    background: {SURFACE2}; border: 1px solid {STROKE2}; border-radius: 8px;
    padding: 7px 10px; color: {TEXT};
}}
QLineEdit:focus {{ border-color: {ACCENT_DIM}; }}
"""
