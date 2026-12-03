"""Render each page to PNG for visual review (no audio is started)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from earsdesk.ui import theme  # noqa: E402
from earsdesk.ui.window import MainWindow  # noqa: E402

OUT = ROOT / "tools"
app = QApplication(sys.argv)
app.setStyle("Fusion")
app.setStyleSheet(theme.STYLESHEET)
app.setFont(theme.font(13))
win = MainWindow()
win.resize(1280, 860)
win.show()

steps = []


def shot(name):
    win.grab().save(str(OUT / name))
    print("saved", name)


def go():
    shot("shot_studio.png")
    win._set_page(1)
    QTimer.singleShot(250, lambda: (shot("shot_apps.png"), win._set_page(2)))
    QTimer.singleShot(500, lambda: (shot("shot_setup.png"), app.quit()))


QTimer.singleShot(700, go)
app.exec()
