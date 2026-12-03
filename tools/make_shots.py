"""Render marketing screenshots into docs/screenshots (no audible output)."""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Use a throw-away profile so personal presets never appear in the screenshots.
SHOT_APPDATA = ROOT / "tools" / "_shot_appdata"
if SHOT_APPDATA.exists():
    shutil.rmtree(SHOT_APPDATA)
SHOT_APPDATA.mkdir(parents=True)
os.environ["APPDATA"] = str(SHOT_APPDATA)

from PySide6.QtCore import QSignalBlocker, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from earsdesk import apps  # noqa: E402
from earsdesk.ui import theme  # noqa: E402
from earsdesk.ui.window import MainWindow  # noqa: E402

OUT = ROOT / "docs" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)

# Never make noise while grabbing frames.
muted = None
try:
    from pycaw.pycaw import AudioUtilities

    ep = AudioUtilities.GetSpeakers().EndpointVolume
    muted = bool(ep.GetMute())
    ep.SetMute(1, None)
except Exception:
    ep = None

app = QApplication(sys.argv)
app.setStyle("Fusion")
app.setStyleSheet(theme.STYLESHEET)
app.setFont(theme.font(13))
win = MainWindow()
win.resize(1440, 900)
win.show()

FAKE_APPS = [
    apps.AppInfo(4104, "Spotify.exe", None, 1.0, 1, 1),
    apps.AppInfo(7320, "Discord.exe", None, 0.85, 1, 1),
    apps.AppInfo(11840, "chrome.exe", None, 0.70, 1, 1),
    apps.AppInfo(5212, "steam.exe", None, 0.60, 1, 1),
]


def apply_preset(name: str):
    for i in range(win.preset_list.count()):
        item = win.preset_list.item(i)
        if item.text() == name:
            win.preset_list.setCurrentItem(item)
            win._apply_preset_item(item)
            return True
    return False


def stage_studio():
    win.mode_seg.set_index(2)
    win._on_mode_changed(2)
    win._start()
    QTimer.singleShot(1500, paint_studio)


def paint_studio():
    apply_preset("Deep Bass")

    blocker = QSignalBlocker(win.source_combo)
    win.source_combo.clear()
    win.source_combo.addItem("Spotify", 4104)
    del blocker
    win.mode_seg.set_index(0)
    win.source_hint.setText("Spotify  /  playing  /  volume 100 %")
    win.live_label.setText("STREAMING")
    win.live_label.setStyleSheet(f"color: {theme.ACCENT};")
    win.live_dot.set_color(theme.ACCENT)
    win.gain_label.setText("+34 dB makeup")
    win._status("Streaming: Spotify -> Headphones", theme.ACCENT)
    win.power.setChecked(True)
    win.grab().save(str(OUT / "studio.png"))
    print("saved studio.png", flush=True)

    win.apps_cache = list(FAKE_APPS)
    win._rebuild_app_rows()
    win._set_page(1)
    QTimer.singleShot(350, paint_apps)


def paint_apps():
    win.grab().save(str(OUT / "apps.png"))
    print("saved apps.png", flush=True)
    win._set_page(2)
    QTimer.singleShot(350, paint_setup)


def paint_setup():
    win.grab().save(str(OUT / "setup.png"))
    print("saved setup.png", flush=True)
    win._stop()
    finish()


def finish():
    if ep is not None and muted is not None:
        ep.SetMute(1 if muted else 0, None)
    shutil.rmtree(SHOT_APPDATA, ignore_errors=True)
    app.quit()


QTimer.singleShot(800, stage_studio)
app.exec()
print("done", flush=True)
