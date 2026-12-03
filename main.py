"""EarsDesk entry point."""
from __future__ import annotations

import ctypes
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPixmap  # noqa: E402
from PySide6.QtNetwork import QLocalServer, QLocalSocket  # noqa: E402
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon  # noqa: E402

from earsdesk.paths import resource  # noqa: E402
from earsdesk.ui import theme  # noqa: E402
from earsdesk.ui.window import MainWindow  # noqa: E402

ASSETS = resource("assets")
APP_ID = "EarsDesk.PerAppEqualizer"


def make_icon() -> QIcon:
    """Fallback mark, identical to assets/logo.png, drawn in code."""
    pm = QPixmap(256, 256)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    g = QLinearGradient(0, 0, 256, 256)
    g.setColorAt(0, QColor("#EEFFA8"))
    g.setColorAt(0.45, QColor("#CDF566"))
    g.setColorAt(1, QColor("#96CE22"))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    p.drawRoundedRect(6, 6, 244, 244, 58, 58)
    p.setBrush(QColor("#0A0C05"))
    bars = (0.20, 0.38, 0.56, 0.68, 0.50, 0.33, 0.19)
    bw, gap = 16.1, 12.8
    total = len(bars) * bw + (len(bars) - 1) * gap
    x = (256 - total) / 2
    for h in bars:
        bh = 256 * h
        p.drawRoundedRect(x, 128 - bh / 2, bw, bh, bw / 2, bw / 2)
        x += bw + gap
    p.end()
    return QIcon(pm)


def load_icon() -> QIcon:
    ico = ASSETS / "earsdesk.ico"
    if ico.exists():
        icon = QIcon(str(ico))
        if not icon.isNull():
            return icon
    return make_icon()


def show_window(win):
    if win.isMinimized():
        win.showNormal()
    else:
        win.show()
    win.raise_()
    win.activateWindow()


def build_tray(app: QApplication, win, icon: QIcon):
    """Keep the EarsDesk logo in the notification area while it runs."""
    if not QSystemTrayIcon.isSystemTrayAvailable():
        return None

    tray = QSystemTrayIcon(icon, app)
    tray.setToolTip("EarsDesk - per-app equalizer")

    menu = QMenu(win)
    act_open = menu.addAction("Open EarsDesk")
    act_open.triggered.connect(lambda: show_window(win))
    menu.addSeparator()
    act_quit = menu.addAction("Quit EarsDesk")

    def quit_app():
        win.quit_on_close = True
        tray.hide()
        win.close()
        app.quit()

    act_quit.triggered.connect(quit_app)
    tray.setContextMenu(menu)

    def on_activated(reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger,
                      QSystemTrayIcon.ActivationReason.DoubleClick):
            show_window(win)

    tray.activated.connect(on_activated)
    tray.show()
    win.tray_icon = tray
    return tray


def connect_existing() -> bool:
    """True when another EarsDesk already runs; asks it to show its window."""
    sock = QLocalSocket()
    sock.connectToServer(APP_ID)
    if not sock.waitForConnected(250):
        return False
    sock.write(b"show")
    sock.flush()
    sock.waitForBytesWritten(250)
    sock.disconnectFromServer()
    return True


def build_single_instance(win) -> QLocalServer:
    server = QLocalServer(win)
    QLocalServer.removeServer(APP_ID)
    server.listen(APP_ID)

    def on_new_connection():
        while server.hasPendingConnections():
            conn = server.nextPendingConnection()
            conn.readyRead.connect(lambda conn=conn: (conn.readAll(), show_window(win)))
            conn.disconnected.connect(conn.deleteLater)

    server.newConnection.connect(on_new_connection)
    return server


def selftest(app: QApplication, icon: QIcon) -> int:
    """Headless check used by the packaged build (writes a report file)."""
    import tempfile
    import time

    from earsdesk import apps  # noqa: F401  (COM before pycaw)
    from earsdesk import presets as preset_store
    from earsdesk.audio_io import DemoSource
    from earsdesk.dsp import DSP
    from earsdesk.engine import Engine
    from pycaw.pycaw import AudioUtilities

    lines = [
        f"frozen={getattr(sys, 'frozen', False)}",
        f"root={resource('.')}",
        f"presets={sorted(preset_store.load_all())}",
        f"icon_sizes={[(s.width(), s.height()) for s in icon.availableSizes()]}",
        f"tray={QSystemTrayIcon.isSystemTrayAvailable()}",
    ]
    ep = AudioUtilities.GetSpeakers().EndpointVolume
    was_muted = bool(ep.GetMute())
    ep.SetMute(1, None)
    eng = None
    try:
        import soundcard as sc

        output = sc.default_speaker().name
        dsp = DSP()
        dsp.limiter = False
        dsp.auto_headroom = False
        eng = Engine(dsp)
        eng.start(DemoSource(), output)
        time.sleep(1.5)
        meter = eng.snapshot_meter()
        lines.append(f"output={output}")
        lines.append(f"engine={eng.status} peak={meter['l']:.3f} detail={eng.detail}")
    except Exception as exc:
        lines.append(f"engine_error={exc!r}")
    finally:
        if eng is not None:
            eng.stop()
        ep.SetMute(1 if was_muted else 0, None)
        lines.append(f"mute_restored={was_muted}")

    text = "\n".join(lines)
    report = Path(tempfile.gettempdir()) / "EarsDesk_selftest.txt"
    report.write_text(text, encoding="utf-8")
    print(text)
    return 0


def main() -> int:
    # Makes the taskbar use the EarsDesk icon instead of pythonw's.
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except Exception:
        pass

    app = QApplication(sys.argv)
    app.setApplicationName("EarsDesk")
    app.setOrganizationName("EarsDesk")
    app.setStyle("Fusion")
    icon = load_icon()
    app.setWindowIcon(icon)
    app.setStyleSheet(theme.STYLESHEET)
    app.setFont(theme.font(13))

    if "--selftest" in sys.argv:
        return selftest(app, icon)

    if connect_existing():
        return 0

    win = MainWindow()
    win.setWindowIcon(icon)
    win.show()
    build_tray(app, win, icon)
    build_single_instance(win)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

