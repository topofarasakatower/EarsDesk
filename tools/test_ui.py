"""UI-level smoke test: demo mode, then app mode against a 2%-attenuated tone."""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from earsdesk import apps  # noqa: E402
from earsdesk.ui import theme  # noqa: E402
from earsdesk.ui.window import MainWindow  # noqa: E402

app = QApplication(sys.argv)
app.setStyle("Fusion")
app.setStyleSheet(theme.STYLESHEET)
app.setFont(theme.font(13))
win = MainWindow()
win.resize(1280, 860)
win.show()

state = {"tone": None}


def phase_demo():
    win.mode_seg.set_index(2)
    win._on_mode_changed(2)
    win._start()
    print("demo start ->", win.engine.status, flush=True)


def check_demo():
    m = win.engine.snapshot_meter()
    print("demo running:", win.engine.running, "peak:", round(m["l"], 3),
          "silent:", round(m["silent_for"], 2), flush=True)
    win.grab().save(str(ROOT / "tools" / "shot_running.png"))
    win._stop()
    print("demo stop ->", win.engine.status, flush=True)

    tone = subprocess.Popen([sys.executable, str(ROOT / "poc" / "tone_wasapi.py"), "30"],
                            stdout=subprocess.PIPE, text=True)
    state["tone"] = tone
    print(tone.stdout.readline().strip(), flush=True)
    QTimer.singleShot(1500, phase_app)


def phase_app():
    win.mode_seg.set_index(0)
    win._on_mode_changed(0)
    win._refresh_apps(force=True)
    QTimer.singleShot(700, start_app)


def start_app():
    pid = state["tone"].pid
    idx = win.source_combo.findData(pid)
    print("tone pid", pid, "combo idx", idx, flush=True)
    if idx < 0:
        print("tone not listed; aborting app phase", flush=True)
        return finish()
    win.source_combo.setCurrentIndex(idx)
    win._start()
    QTimer.singleShot(1800, check_app)


def check_app():
    m = win.engine.snapshot_meter()
    print("app running:", win.engine.running, "status:", win.engine.status,
          "peak:", round(m["l"], 3), "expect ~0.35", flush=True)
    att = win.attenuator
    if att:
        print("saved sessions:", len(att.saved), "level:", att.level, flush=True)
    win._stop()
    vol = [s.volume for s in apps.iter_sessions() if s.pid == state["tone"].pid]
    print("volume after stop:", [round(v, 3) for v in vol], flush=True)
    finish()


def finish():
    if state["tone"]:
        state["tone"].terminate()
    app.quit()


QTimer.singleShot(900, phase_demo)
QTimer.singleShot(3000, check_demo)
app.exec()
print("ui test done", flush=True)
