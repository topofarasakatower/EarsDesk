"""Main window: rail navigation, EQ studio, app picker, settings."""
from __future__ import annotations

import math
import os
import sys
import time
from pathlib import Path

import numpy as np
import psutil
from PySide6.QtCore import QByteArray, QFileInfo, QPointF, QRectF, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFontMetrics,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QComboBox,
    QFileDialog,
    QFileIconProvider,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __version__, apps, config
from .. import presets as preset_store
from ..audio_io import DeviceCapture, DemoSource, ProcessCapture, find_cable, list_outputs
from ..dsp import DSP, GAIN_LIMIT
from ..engine import Engine
from ..presets import Preset
from . import theme as T
from .widgets import (
    BandStrip,
    Card,
    Dot,
    EqGraph,
    Knob,
    LevelMeter,
    NavButton,
    Segmented,
    Toggle,
    draw_icon,
)

APP_DIR = Path(os.environ.get("APPDATA", Path.home())) / "EarsDesk"


class AppScanThread(QThread):
    """Session enumeration costs ~85 ms, so keep it off the UI thread."""

    done = Signal(object)

    def run(self):
        try:
            import comtypes

            comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        except Exception:
            pass
        try:
            result = apps.list_apps()
        except Exception:
            result = []
        self.done.emit(result)


def pretty_app(name: str) -> str:
    base = name[:-4] if name.lower().endswith(".exe") else name
    known = {
        "msedgewebview2": "Edge WebView", "msedge": "Microsoft Edge",
        "chrome": "Chrome", "firefox": "Firefox", "spotify": "Spotify",
        "discord": "Discord", "steam": "Steam", "thorium": "Thorium",
        "vlc": "VLC", "wmplayer": "Windows Media Player", "teams": "Teams",
        "telegram": "Telegram", "obs64": "OBS Studio",
    }
    low = base.lower()
    if low in known:
        return known[low]
    return (base[:1].upper() + base[1:]) if base else name


class Logo(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(44, 44)
        self._src = QPixmap(str(Path(__file__).resolve().parents[2] / "assets" / "logo.png"))
        self._pm: QPixmap | None = None
        self._pm_dpr = 0.0

    def _scaled(self) -> QPixmap:
        dpr = self.devicePixelRatioF()
        if self._pm is None or dpr != self._pm_dpr:
            if self._src.isNull():
                return QPixmap()
            self._pm = self._src.scaled(
                int(44 * dpr), int(44 * dpr),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self._pm.setDevicePixelRatio(dpr)
            self._pm_dpr = dpr
        return self._pm

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        pm = self._scaled()
        if not pm.isNull():
            p.drawPixmap(0, 0, pm)
            return
        # fallback: same mark drawn in code
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        g = QLinearGradient(0, 0, 44, 44)
        g.setColorAt(0, QColor("#EEFFA8"))
        g.setColorAt(1, QColor("#96CE22"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(QRectF(0, 0, 44, 44), 10, 10)
        p.setBrush(QColor("#0A0C05"))
        for i, h in enumerate((0.20, 0.38, 0.56, 0.68, 0.50, 0.33, 0.19)):
            bh = 44 * h
            p.drawRoundedRect(QRectF(4.2 + i * 5.15, 22 - bh / 2, 2.8, bh), 1.4, 1.4)


class PowerButton(QAbstractButton):
    def __init__(self):
        super().__init__()
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(138, 44)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        on = self.isChecked()
        if on:
            p.setBrush(T.color(T.SURFACE2))
            p.setPen(QPen(T.color(T.ACCENT_DIM), 1.2))
        else:
            g = QLinearGradient(0, 0, 0, r.height())
            g.setColorAt(0, QColor("#D8FF7C"))
            g.setColorAt(1, QColor("#B4E43F"))
            p.setBrush(g)
            p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(r, 12, 12)
        col = T.color(T.ACCENT) if on else QColor("#0A0C05")
        draw_icon(p, "stop" if on else "play",
                  QRectF(20, r.height() / 2 - 9, 18, 18), col, 1.6)
        p.setFont(T.font(12, 700, spacing=0.8))
        p.setPen(col)
        p.drawText(QRectF(42, 0, r.width() - 50, r.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                   "STOP" if on else "START")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("EarsDesk - Per-App Equalizer")
        self.setMinimumSize(1180, 800)
        self.resize(1280, 860)

        self.dsp = DSP()
        self.engine = Engine(self.dsp)
        self.cfg = config.load()
        self.presets: dict[str, Preset] = preset_store.load_all()
        self.attenuator: apps.Attenuator | None = None
        self.apps_cache: list[apps.AppInfo] = []
        self._app_sig = None
        self._icons: dict[str, QIcon] = {}
        self._icon_provider = QFileIconProvider()
        self._last_app_refresh = 0.0
        self._last_att_refresh = 0.0
        self._eq_dirty_at = 0.0
        self._current_preset = ""
        self._scanning = False
        self.tray_icon = None
        self.quit_on_close = False
        self._tray_hint_shown = False

        self._build()
        self._restore()
        apps.recover_pending()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(33)

    # ------------------------------------------------------------------ UI
    def _build(self):
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        outer.addWidget(self._build_rail())

        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setContentsMargins(26, 18, 26, 12)
        cl.setSpacing(14)
        cl.addLayout(self._build_topbar())
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_studio())
        self.stack.addWidget(self._build_apps_page())
        self.stack.addWidget(self._build_settings())
        cl.addWidget(self.stack, 1)
        cl.addLayout(self._build_statusbar())
        outer.addWidget(content, 1)

        self._set_page(0)

    def _build_rail(self) -> QWidget:
        rail = QWidget()
        rail.setFixedWidth(76)
        rail.setStyleSheet(
            f"background: {T.BG2}; border-right: 1px solid {T.STROKE};"
        )
        v = QVBoxLayout(rail)
        v.setContentsMargins(6, 16, 6, 12)
        v.setSpacing(6)
        logo = Logo()
        lw = QHBoxLayout()
        lw.addStretch(1)
        lw.addWidget(logo)
        lw.addStretch(1)
        v.addLayout(lw)
        v.addSpacing(18)

        self.nav = []
        for kind, text in (("eq", "Studio"), ("apps", "Apps"), ("gear", "Setup")):
            b = NavButton(kind, text)
            b.clicked.connect(lambda _=False, i=len(self.nav): self._set_page(i))
            v.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)
            self.nav.append(b)
        v.addStretch(1)
        ver = QLabel(f"v{__version__}")
        ver.setObjectName("Hint")
        ver.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(ver)
        return rail

    def _build_topbar(self) -> QHBoxLayout:
        bar = QHBoxLayout()
        bar.setSpacing(14)
        titles = QVBoxLayout()
        titles.setSpacing(1)
        t = QLabel("EarsDesk")
        t.setObjectName("Title")
        t.setFont(T.font(23, 600, display=True, spacing=0.2))
        s = QLabel("PER-APP EQUALIZER  /  NO VIRTUAL CABLE NEEDED")
        s.setObjectName("Subtitle")
        s.setFont(T.font(10, 600, spacing=1.2))
        titles.addWidget(t)
        titles.addWidget(s)
        bar.addLayout(titles)
        bar.addStretch(1)

        out_box = QVBoxLayout()
        out_box.setSpacing(4)
        ol = QLabel("OUTPUT")
        ol.setObjectName("CardTitle")
        ol.setFont(T.font(9, 600, spacing=1.2))
        self.output_combo = QComboBox()
        self.output_combo.setMinimumWidth(250)
        self.output_combo.currentTextChanged.connect(self._on_output_changed)
        out_box.addWidget(ol)
        out_box.addWidget(self.output_combo)
        bar.addLayout(out_box)

        self.power = PowerButton()
        self.power.clicked.connect(self._toggle_power)
        bar.addWidget(self.power, 0, Qt.AlignmentFlag.AlignBottom)
        return bar

    # ---------------------------------------------------------------- studio
    def _build_studio(self) -> QWidget:
        page = QWidget()
        h = QHBoxLayout(page)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(16)

        left = QVBoxLayout()
        left.setSpacing(16)

        eq = Card("Equalizer")
        meter_row = QWidget()
        mr = QHBoxLayout(meter_row)
        mr.setContentsMargins(0, 0, 0, 0)
        mr.setSpacing(6)
        for name in ("L", "R"):
            lab = QLabel(name)
            lab.setObjectName("Hint")
            lab.setFont(T.font(9, 600))
            m = LevelMeter()
            m.setFixedWidth(56)
            mr.addWidget(lab)
            mr.addWidget(m)
            if name == "L":
                self.meter_l = m
            else:
                self.meter_r = m
        eq.add_header_widget(meter_row)

        self.graph = EqGraph(self.dsp)
        self.graph.changed.connect(self._on_eq_changed)
        eq.v.addWidget(self.graph, 1)
        self.strip = BandStrip(self.dsp)
        self.strip.changed.connect(self._on_eq_changed)
        eq.add(self.strip)
        left.addWidget(eq, 1)

        shape = Card("Shape")
        row = QHBoxLayout()
        row.setSpacing(4)
        self.knob_bass = Knob("BASS", 0, 18, 0, "dB", T.ACCENT2)
        self.knob_sub = Knob("SUB", 0, 18, 0, "dB", T.ACCENT2)
        self.knob_bass.valueChanged.connect(lambda v: self._set_macro(0, v))
        self.knob_sub.valueChanged.connect(lambda v: self._set_macro(1, v))
        row.addWidget(self.knob_bass)
        row.addWidget(self.knob_sub)
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.VLine)
        sep.setStyleSheet(f"color: {T.STROKE};")
        sep.setFixedHeight(70)
        row.addSpacing(8)
        row.addWidget(sep)
        row.addSpacing(8)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(2)
        self.tg_limiter = Toggle("Limiter")
        self.tg_mono = Toggle("Mono")
        self.tg_headroom = Toggle("Auto headroom")
        self.tg_bypass = Toggle("Bypass")
        grid.addWidget(self.tg_limiter, 0, 0)
        grid.addWidget(self.tg_mono, 0, 1)
        grid.addWidget(self.tg_headroom, 1, 0)
        grid.addWidget(self.tg_bypass, 1, 1)
        row.addLayout(grid)
        row.addStretch(1)
        shape.v.addLayout(row)
        left.addWidget(shape)

        h.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(16)
        right.addWidget(self._build_source_card())
        right.addWidget(self._build_presets_card(), 1)
        rw = QWidget()
        rw.setLayout(right)
        rw.setFixedWidth(330)
        right.setContentsMargins(0, 0, 0, 0)
        h.addWidget(rw)
        return page

    def _build_source_card(self) -> Card:
        card = Card("Source")
        self.mode_seg = Segmented(["APP", "CABLE", "DEMO"])
        self.mode_seg.changed.connect(self._on_mode_changed)
        card.add(self.mode_seg)

        self.source_combo = QComboBox()
        self.source_combo.currentIndexChanged.connect(self._on_source_changed)
        card.add(self.source_combo)

        self.source_hint = QLabel("")
        self.source_hint.setObjectName("Hint")
        self.source_hint.setWordWrap(True)
        self.source_hint.setMinimumHeight(48)
        self.source_hint.setAlignment(Qt.AlignmentFlag.AlignTop)
        card.add(self.source_hint)

        live = QHBoxLayout()
        live.setSpacing(7)
        self.live_dot = Dot()
        self.live_label = QLabel("IDLE")
        self.live_label.setFont(T.font(9, 700, spacing=1.0))
        self.live_label.setStyleSheet(f"color: {T.MUTED};")
        live.addWidget(self.live_dot)
        live.addWidget(self.live_label)
        live.addStretch(1)
        self.gain_label = QLabel("")
        self.gain_label.setObjectName("Hint")
        live.addWidget(self.gain_label)
        card.v.addLayout(live)
        return card

    def _build_presets_card(self) -> Card:
        card = Card("Presets")
        self.preset_list = QListWidget()
        self.preset_list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.preset_list.setSpacing(0)
        self.preset_list.setUniformItemSizes(True)
        self.preset_list.setStyleSheet(
            "QListWidget::item { padding: 7px 12px; margin: 1px 0; }"
        )
        self.preset_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.preset_list.customContextMenuRequested.connect(self._preset_menu)
        self.preset_list.itemClicked.connect(self._apply_preset_item)
        card.v.addWidget(self.preset_list, 1)
        row = QHBoxLayout()
        row.setSpacing(6)
        b_save = QPushButton("Save as...")
        b_save.setObjectName("Ghost")
        b_save.clicked.connect(self._save_preset)
        b_imp = QPushButton("Import...")
        b_imp.setObjectName("Ghost")
        b_imp.clicked.connect(self._import_presets)
        b_flat = QPushButton("Flat")
        b_flat.setObjectName("Ghost")
        b_flat.clicked.connect(self._flatten)
        row.addWidget(b_save)
        row.addWidget(b_imp)
        row.addWidget(b_flat)
        card.v.addLayout(row)
        return card

    # ------------------------------------------------------------------ apps
    def _build_apps_page(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(16)

        card = Card("Playing apps")
        b_ref = QPushButton("Refresh")
        b_ref.setObjectName("Ghost")
        b_ref.clicked.connect(lambda: self._refresh_apps(force=True))
        card.add_header_widget(b_ref)
        self.apps_scroll = QScrollArea()
        self.apps_scroll.setWidgetResizable(True)
        self.apps_host = QWidget()
        self.apps_v = QVBoxLayout(self.apps_host)
        self.apps_v.setContentsMargins(0, 0, 4, 0)
        self.apps_v.setSpacing(6)
        self.apps_v.addStretch(1)
        self.apps_scroll.setWidget(self.apps_host)
        card.v.addWidget(self.apps_scroll, 1)
        v.addWidget(card, 1)

        info = Card("How cable-free mode works")
        txt = QLabel(
            "EarsDesk taps the audio of one app directly with the Windows process "
            "loopback API. Because that tap sits after the app's volume node, the app's "
            "own output is lowered to a whisper and the equalized copy is lifted back up "
            "in the DSP, so you only hear the processed sound, with no virtual cable "
            "and no second device."
        )
        txt.setWordWrap(True)
        txt.setStyleSheet(f"color: {T.DIM}; font-size: 12px;")
        info.add(txt)
        note = QLabel(
            "Keep the app volume above zero. A hard mute stops the tap, so EarsDesk uses "
            "a near-silent level instead and restores your original volume when you stop."
        )
        note.setWordWrap(True)
        note.setObjectName("Hint")
        info.add(note)
        row = QHBoxLayout()
        b_restore = QPushButton("Restore app volumes")
        b_restore.setObjectName("Ghost")
        b_restore.clicked.connect(self._restore_volumes)
        row.addWidget(b_restore)
        row.addStretch(1)
        info.v.addLayout(row)
        v.addWidget(info)
        return page

    def _build_settings(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(16)

        audio = Card("Audio")
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(12)

        grid.addWidget(self._label("Output device"), 0, 0)
        self.settings_output = QComboBox()
        self.settings_output.currentTextChanged.connect(self._on_output_changed)
        grid.addWidget(self.settings_output, 0, 1)

        grid.addWidget(self._label("App attenuation"), 1, 0)
        att_box = QHBoxLayout()
        self.att_slider = QSlider(Qt.Orientation.Horizontal)
        self.att_slider.setRange(5, 100)
        self.att_slider.setFixedWidth(240)
        self.att_value = QLabel("2.0 %  (-34 dB)")
        self.att_value.setObjectName("Value")
        self.att_slider.valueChanged.connect(self._on_attenuation)
        att_box.addWidget(self.att_slider)
        att_box.addWidget(self.att_value)
        att_box.addStretch(1)
        grid.addLayout(att_box, 1, 1)

        grid.addWidget(self._label("Output trim"), 2, 0)
        trim_box = QHBoxLayout()
        self.trim_slider = QSlider(Qt.Orientation.Horizontal)
        self.trim_slider.setRange(-12, 12)
        self.trim_slider.setFixedWidth(240)
        self.trim_value = QLabel("0.0 dB")
        self.trim_value.setObjectName("Value")
        self.trim_slider.valueChanged.connect(self._on_trim)
        trim_box.addWidget(self.trim_slider)
        trim_box.addWidget(self.trim_value)
        trim_box.addStretch(1)
        grid.addLayout(trim_box, 2, 1)
        grid.setColumnStretch(2, 1)
        audio.v.addLayout(grid)
        v.addWidget(audio)

        startup = Card("Startup")
        row = QHBoxLayout()
        self.tg_autostart = Toggle("Open EarsDesk when Windows starts")
        self.tg_autostart.toggled.connect(self._on_autostart)
        row.addWidget(self.tg_autostart)
        row.addStretch(1)
        startup.v.addLayout(row)
        v.addWidget(startup)

        about = Card("About")
        a = QLabel(
            f"EarsDesk {__version__}  /  Windows 11  /  WASAPI process loopback\n"
            "11-band parametric EQ, bass/sub macros, limiter and spectrum. "
            "Presets from the Ears browser extension are supported as-is."
        )
        a.setWordWrap(True)
        a.setStyleSheet(f"color: {T.DIM}; font-size: 12px;")
        about.add(a)
        v.addWidget(about)
        v.addStretch(1)
        return page

    def _label(self, text: str) -> QLabel:
        lab = QLabel(text)
        lab.setStyleSheet(f"color: {T.DIM}; font-size: 12px;")
        return lab

    def _build_statusbar(self) -> QHBoxLayout:
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.status_dot = Dot()
        self.status_label = QLabel("Ready")
        self.status_label.setObjectName("Hint")
        bar.addWidget(self.status_dot)
        bar.addWidget(self.status_label)
        bar.addStretch(1)
        info = QLabel("48 kHz  /  10 ms blocks  /  11 bands")
        info.setObjectName("Hint")
        bar.addWidget(info)
        return bar

    # ---------------------------------------------------------------- state
    def _restore(self):
        outputs = list_outputs()
        self.output_combo.blockSignals(True)
        self.settings_output.blockSignals(True)
        for c in (self.output_combo, self.settings_output):
            c.clear()
            c.addItems(outputs)
        want = self.cfg.get("output") or (outputs[0] if outputs else "")
        for c in (self.output_combo, self.settings_output):
            if want in outputs:
                c.setCurrentText(want)
        self.output_combo.blockSignals(False)
        self.settings_output.blockSignals(False)

        gains = np.array(self.cfg.get("gains", [0] * 11), dtype=float)
        freqs = np.array(self.cfg.get("freqs", self.dsp.freqs), dtype=float)
        self.dsp.set_gains(gains, freqs)
        self.dsp.trim_db = float(self.cfg.get("trim_db", 0.0))
        self.dsp.limiter = bool(self.cfg.get("limiter", True))
        self.dsp.mono = bool(self.cfg.get("mono", False))
        self.dsp.auto_headroom = bool(self.cfg.get("auto_headroom", True))
        self.dsp.bypass = bool(self.cfg.get("bypass", False))

        self.tg_limiter.setChecked(self.dsp.limiter)
        self.tg_mono.setChecked(self.dsp.mono)
        self.tg_headroom.setChecked(self.dsp.auto_headroom)
        self.tg_bypass.setChecked(self.dsp.bypass)
        self.tg_limiter.toggled.connect(lambda v: self._set_flag("limiter", v))
        self.tg_mono.toggled.connect(lambda v: self._set_flag("mono", v))
        self.tg_headroom.toggled.connect(lambda v: self._set_flag("auto_headroom", v))
        self.tg_bypass.toggled.connect(lambda v: self._set_flag("bypass", v))

        self.att_slider.blockSignals(True)
        self.att_slider.setValue(int(round(float(self.cfg["attenuation"]) * 1000)))
        self.att_slider.blockSignals(False)
        self._on_attenuation(self.att_slider.value(), save=False)

        self.trim_slider.blockSignals(True)
        self.trim_slider.setValue(int(round(self.dsp.trim_db)))
        self.trim_slider.blockSignals(False)
        self._on_trim(self.trim_slider.value(), save=False)

        self.tg_autostart.blockSignals(True)
        self.tg_autostart.setChecked(bool(self.cfg.get("autostart", False)))
        self.tg_autostart.blockSignals(False)

        geo = self.cfg.get("geometry")
        if geo:
            try:
                self.restoreGeometry(QByteArray.fromBase64(geo.encode()))
            except Exception:
                pass

        self._reload_presets()
        mode = int(self.cfg.get("mode", 0))
        self.mode_seg.set_index(mode)
        self._on_mode_changed(mode, save=False)
        self._refresh_apps(force=True)
        self._sync_knobs()

    def _set_page(self, index: int):
        self.stack.setCurrentIndex(index)
        for i, b in enumerate(self.nav):
            b.setChecked(i == index)
        if index == 1:
            self._refresh_apps(force=True)

    # ---------------------------------------------------------------- source
    def _on_mode_changed(self, index: int, save: bool = True):
        self.cfg["mode"] = index
        if save:
            config.save(self.cfg)
        self.source_combo.blockSignals(True)
        self.source_combo.clear()
        if index == 0:
            self._fill_app_combo()
            self.source_hint.setText(
                "Pick the app you want equalized. Its volume is lowered to a whisper "
                "while running, then restored when you stop."
            )
        elif index == 1:
            cable = find_cable()
            if cable:
                self.source_combo.addItem(cable)
                self.source_hint.setText(
                    "Cable mode: capture a virtual cable and render to your output. "
                    "Route the app to CABLE Input in Windows volume mixer."
                )
            else:
                self.source_combo.addItem("No virtual cable detected")
                self.source_hint.setText(
                    "Optional zero-echo mode. Install VB-CABLE (free) and route apps to "
                    "CABLE Input. App mode already works without it."
                )
        else:
            self.source_combo.addItem("Built-in demo loop")
            self.source_hint.setText(
                "A synthesized loop plays through the EQ. Nothing else on the system "
                "is touched - perfect for auditioning presets."
            )
        self.source_combo.blockSignals(False)
        self._update_gain_label()

    def _fill_app_combo(self):
        self.source_combo.blockSignals(True)
        self.source_combo.clear()
        self.source_combo.addItem("Select an app...", 0)
        if not self.apps_cache:
            self.source_combo.addItem("No apps playing audio", 0)
        for a in self.apps_cache:
            icon = self._app_icon(a.exe)
            if icon is not None:
                self.source_combo.addItem(icon, pretty_app(a.name), a.pid)
            else:
                self.source_combo.addItem(pretty_app(a.name), a.pid)
        want = self.cfg.get("app_pid") or 0
        idx = self.source_combo.findData(want)
        self.source_combo.setCurrentIndex(idx if idx > 0 else 0)
        self.source_combo.blockSignals(False)

    def _on_source_changed(self, _):
        pid = self.source_combo.currentData()
        if isinstance(pid, int) and pid:
            self.cfg["app_pid"] = pid
            self.cfg["app_name"] = self.source_combo.currentText()
            config.save(self.cfg)
            bound = (self.cfg.get("app_presets") or {}).get(self.cfg["app_name"])
            if bound and bound in self.presets and bound != self._current_preset:
                for i in range(self.preset_list.count()):
                    it = self.preset_list.item(i)
                    if it.text() == bound:
                        self.preset_list.setCurrentItem(it)
                        self._apply_preset_item(it)
                        break
            if self.engine.running and self.mode_seg.index() == 0:
                self._start()

    def _update_gain_label(self):
        level = float(self.cfg.get("attenuation", 0.02))
        db = 20 * math.log10(1.0 / max(level, 1e-4))
        self.gain_label.setText(f"+{db:.0f} dB makeup")

    def _on_output_changed(self, name: str):
        if not name:
            return
        self.cfg["output"] = name
        config.save(self.cfg)
        for c in (self.output_combo, self.settings_output):
            if c.currentText() != name:
                c.blockSignals(True)
                c.setCurrentText(name)
                c.blockSignals(False)
        self.engine.set_output(name)
        if self.engine.running:
            self._start()

    # --------------------------------------------------------------- presets
    def _reload_presets(self):
        self.presets = preset_store.load_all()
        self.preset_list.clear()
        current = self.cfg.get("preset") or ""
        for name in sorted(self.presets, key=lambda n: (not self.presets[n].builtin, n.lower())):
            item = QListWidgetItem(name)
            p = self.presets[name]
            item.setToolTip(
                " / ".join(f"{g:+.1f}" for g in p.gains if abs(g) > 0.05) or "flat"
            )
            self.preset_list.addItem(item)
            if name == current:
                self.preset_list.setCurrentItem(item)
                self._current_preset = name

    def _apply_preset_item(self, item: QListWidgetItem):
        name = item.text()
        p = self.presets.get(name)
        if not p:
            return
        self.dsp.set_gains(p.gains, p.freqs)
        self._current_preset = name
        self.cfg["preset"] = name
        self._persist_eq()
        self._sync_knobs()
        self.graph.update()
        self.strip.update()
        self._status(f'Preset "{name}" loaded', T.ACCENT)

    def _preset_menu(self, pos):
        item = self.preset_list.itemAt(pos)
        if not item:
            return
        name = item.text()
        p = self.presets.get(name)
        if not p:
            return
        menu = QMenu(self)
        act_save = menu.addAction("Overwrite with current EQ")
        act_bind = menu.addAction("Bind to current app")
        act_bind.setEnabled(bool(self.cfg.get("app_name")))
        act_del = menu.addAction("Delete preset")
        act_del.setEnabled(not p.builtin)
        chosen = menu.exec(self.preset_list.mapToGlobal(pos))
        if chosen is act_save:
            preset_store.save(Preset(name, self.dsp.freqs.copy(), self.dsp.gains(),
                                     self.dsp.qs.copy(), p.builtin))
            self._reload_presets()
            self._status(f'Saved "{name}"', T.ACCENT)
        elif chosen is act_bind:
            app_name = self.cfg.get("app_name") or ""
            if app_name:
                bindings = dict(self.cfg.get("app_presets") or {})
                bindings[app_name] = name
                self.cfg["app_presets"] = bindings
                config.save(self.cfg)
                self._status(f'"{app_name}" now loads "{name}"', T.ACCENT)
        elif chosen is act_del:
            preset_store.delete(name)
            if self.cfg.get("preset") == name:
                self.cfg["preset"] = ""
            self._reload_presets()
            self._status(f'Deleted "{name}"', T.DIM)

    def _save_preset(self):
        name, ok = QInputDialog.getText(self, "Save preset", "Preset name:")
        if not ok or not name.strip():
            return
        p = Preset(name.strip(), self.dsp.freqs.copy(), self.dsp.gains(),
                   self.dsp.qs.copy())
        preset_store.save(p)
        self.cfg["preset"] = p.name
        self._reload_presets()
        self._status(f'Preset "{p.name}" saved', T.ACCENT)

    def _import_presets(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import presets", "", "JSON (*.json)")
        if not path:
            return
        try:
            loaded = preset_store.import_file(path)
        except Exception as exc:
            self._status(f"Import failed: {exc}", T.DANGER)
            return
        self._reload_presets()
        self._status(f"Imported {len(loaded)} preset(s)", T.ACCENT)

    def _flatten(self):
        self.dsp.set_gains(np.zeros(11))
        self._current_preset = ""
        self.cfg["preset"] = ""
        self._persist_eq()
        self._sync_knobs()
        self.graph.update()
        self.strip.update()

    def _sync_knobs(self):
        g = self.dsp.gains()
        self.knob_bass.set_value(float(g[0]))
        self.knob_sub.set_value(float(g[1]))

    def _set_macro(self, index: int, value: float):
        self.dsp.set_band(index, value)
        self._persist_eq()
        self.graph.update()
        self.strip.update()

    def _on_eq_changed(self):
        self._persist_eq()
        self._sync_knobs()
        self.strip.update()

    def _persist_eq(self):
        self.cfg["gains"] = [float(x) for x in self.dsp.gains()]
        self.cfg["freqs"] = [float(x) for x in self.dsp.freqs]
        self._eq_dirty_at = time.time()

    def _set_flag(self, key: str, value: bool):
        setattr(self.dsp, key, value)
        self.cfg[key] = value
        config.save(self.cfg)

    def _on_attenuation(self, value: int, save: bool = True):
        level = max(0.005, min(0.10, value / 1000.0))
        self.cfg["attenuation"] = level
        db = 20 * math.log10(1.0 / level)
        self.att_value.setText(f"{level * 100:.1f} %  (-{db:.0f} dB)")
        self._update_gain_label()
        if save:
            config.save(self.cfg)

    def _on_trim(self, value: int, save: bool = True):
        self.dsp.trim_db = float(value)
        self.cfg["trim_db"] = float(value)
        self.trim_value.setText(f"{value:+.1f} dB")
        if save:
            config.save(self.cfg)

    # ----------------------------------------------------------------- audio
    def _toggle_power(self):
        if self.engine.running:
            self._stop()
        else:
            self._start()

    def _start(self):
        output = self.output_combo.currentText().strip()
        if not output:
            self._status("No output device selected", T.DANGER)
            return
        mode = self.mode_seg.index()
        if self.engine.running:
            self.engine.stop()
            if self.attenuator:
                self.attenuator.restore()
                self.attenuator = None

        if mode == 0:
            pid = self.source_combo.currentData()
            if not isinstance(pid, int) or pid <= 0:
                self._status("Pick an app that is playing audio", T.DANGER)
                return
            level = float(self.cfg.get("attenuation", 0.02))
            att = apps.Attenuator(pid, level)
            if not att.apply():
                self._status("That app has no audio session yet - press play first", T.DANGER)
                return
            self.attenuator = att
            self.dsp.comp_db = 20 * math.log10(1.0 / level)
            source = ProcessCapture(pid)
            label = self.source_combo.currentText()
        elif mode == 1:
            device = self.source_combo.currentText()
            if not find_cable():
                self._status("No virtual cable installed - APP mode works without one", T.DANGER)
                return
            self.dsp.comp_db = 0.0
            source = DeviceCapture(device)
            label = device
        else:
            self.dsp.comp_db = 0.0
            source = DemoSource()
            label = "Demo loop"

        self.engine.start(source, output)
        self.power.setChecked(True)
        self._status(f"Starting: {label} -> {output}", T.WARN)

    def _stop(self):
        self.engine.stop()
        if self.attenuator:
            self.attenuator.restore()
            self.attenuator = None
        self.dsp.comp_db = 0.0
        self.power.setChecked(False)
        self.live_dot.set_color(T.MUTED)
        self.live_label.setText("IDLE")
        self.live_label.setStyleSheet(f"color: {T.MUTED};")
        self._status("Stopped - app volume restored", T.DIM)

    def _restore_volumes(self):
        n = apps.recover_pending()
        self._status(f"Restored {n} app session(s)" if n else "Nothing to restore", T.ACCENT)

    # ---------------------------------------------------------------- refresh
    def _app_icon(self, exe: str | None) -> QIcon | None:
        if not exe:
            return None
        if exe in self._icons:
            return self._icons[exe] or None
        try:
            icon = self._icon_provider.icon(QFileInfo(exe))
            if icon.isNull():
                self._icons[exe] = QIcon()
                return None
            self._icons[exe] = icon
            return icon
        except Exception:
            self._icons[exe] = QIcon()
            return None

    def _refresh_apps(self, force: bool = False):
        if self._scanning:
            return
        now = time.time()
        if not force and now - self._last_app_refresh < 2.0:
            return
        self._last_app_refresh = now
        self._scanning = True
        th = AppScanThread(self)
        th.done.connect(self._on_apps_scanned)
        th.finished.connect(th.deleteLater)
        th.start()

    def _on_apps_scanned(self, infos):
        self._scanning = False
        infos = list(infos or [])
        sig = tuple((a.pid, a.state, a.name) for a in infos)
        if sig == self._app_sig and self.apps_cache:
            return
        self._app_sig = sig
        self.apps_cache = infos
        if not self.engine.running and self.mode_seg.index() == 0:
            self._fill_app_combo()
        self._rebuild_app_rows()

    def _rebuild_app_rows(self):
        while self.apps_v.count() > 1:
            item = self.apps_v.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        if not self.apps_cache:
            lab = QLabel("Nothing is playing audio right now.")
            lab.setObjectName("Hint")
            self.apps_v.insertWidget(0, lab)
            return
        for info in self.apps_cache:
            self.apps_v.insertWidget(self.apps_v.count() - 1, self._app_row(info))

    def _app_row(self, info: apps.AppInfo) -> QWidget:
        row = QFrame()
        row.setObjectName("Inset")
        row.setFixedHeight(62)
        selected = (info.pid == self.source_combo.currentData()
                    and self.mode_seg.index() == 0)
        if selected:
            row.setStyleSheet(
                f"QFrame#Inset {{ background: #151C0F; border: 1px solid {T.ACCENT_DIM};"
                " border-radius: 10px; }}"
            )
        h = QHBoxLayout(row)
        h.setContentsMargins(12, 8, 12, 8)
        h.setSpacing(12)

        icon_lab = QLabel()
        icon_lab.setFixedSize(34, 34)
        icon = self._app_icon(info.exe)
        if icon is not None:
            icon_lab.setPixmap(icon.pixmap(30, 30))
        else:
            icon_lab.setText(pretty_app(info.name)[:1].upper())
            icon_lab.setAlignment(Qt.AlignmentFlag.AlignCenter)
            icon_lab.setStyleSheet(
                f"background: {T.SURFACE3}; border-radius: 9px; color: {T.ACCENT};"
                " font-weight: 700; font-size: 14px;"
            )
        h.addWidget(icon_lab)

        v = QVBoxLayout()
        v.setSpacing(1)
        name = QLabel(pretty_app(info.name))
        name.setFont(T.font(13, 600))
        state = "playing" if info.state == 1 else "idle"
        sub = QLabel(f"PID {info.pid}  /  {state}  /  volume {info.volume * 100:.0f} %")
        sub.setObjectName("Hint")
        v.addWidget(name)
        v.addWidget(sub)
        h.addLayout(v)
        h.addStretch(1)

        btn = QPushButton("Equalize" if not selected else "Selected")
        btn.setObjectName("Accent" if not selected else "Ghost")
        btn.setFixedWidth(104)
        btn.clicked.connect(lambda _=False, pid=info.pid: self._use_app(pid))
        h.addWidget(btn)
        return row

    def _use_app(self, pid: int):
        idx = self.source_combo.findData(pid)
        if idx >= 0:
            self.source_combo.setCurrentIndex(idx)
        self.cfg["app_pid"] = pid
        config.save(self.cfg)
        self._rebuild_app_rows()
        self._set_page(0)
        self._status("App selected - press START", T.DIM)

    def _on_autostart(self, on: bool):
        self.cfg["autostart"] = bool(on)
        config.save(self.cfg)
        try:
            import winreg

            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
                0, winreg.KEY_SET_VALUE,
            )
            if on:
                if getattr(sys, "frozen", False):
                    command = f'"{sys.executable}"'
                else:
                    pythonw = sys.executable.replace("python.exe", "pythonw.exe")
                    script = Path(__file__).resolve().parents[2] / "main.py"
                    command = f'"{pythonw}" "{script}"'
                winreg.SetValueEx(key, "EarsDesk", 0, winreg.REG_SZ, command)
            else:
                try:
                    winreg.DeleteValue(key, "EarsDesk")
                except FileNotFoundError:
                    pass
        except Exception as exc:
            self._status(f"Autostart failed: {exc}", T.DANGER)

    # ------------------------------------------------------------------ tick
    def _tick(self):
        if self._eq_dirty_at and time.time() - self._eq_dirty_at > 1.5:
            config.save(self.cfg)
            self._eq_dirty_at = 0.0
        meter = self.engine.snapshot_meter()
        self.meter_l.set_level(meter["l"])
        self.meter_r.set_level(meter["r"])
        if self.engine.running:
            self.graph.set_spectrum(meter["spec"])

        status = self.engine.status
        if status == "error":
            self._status(f"Audio error: {self.engine.detail}", T.DANGER)
            self.engine.stop()
            if self.attenuator:
                self.attenuator.restore()
                self.attenuator = None
            self.dsp.comp_db = 0.0
            self.power.setChecked(False)
            return

        if status == "running":
            self.live_dot.set_color(T.ACCENT)
            self.live_label.setText("STREAMING")
            self.live_label.setStyleSheet(f"color: {T.ACCENT};")
            if meter["silent_for"] > 1.5:
                self._status("Streaming - waiting for audio from the app...", T.WARN)
            else:
                self._status("Streaming", T.ACCENT)
            now = time.time()
            if self.attenuator and now - self._last_att_refresh > 1.0:
                self._last_att_refresh = now
                self.attenuator.refresh()
                if not self._pid_alive(self.attenuator.pid):
                    self._stop()
                    self._status("App closed - volume restored", T.DIM)
        elif status == "starting":
            self.live_dot.set_color(T.WARN)
            self.live_label.setText("CONNECTING")
            self.live_label.setStyleSheet(f"color: {T.WARN};")
        else:
            self.live_dot.set_color(T.MUTED)
            self.live_label.setText("IDLE")
            self.live_label.setStyleSheet(f"color: {T.MUTED};")

        if not self.engine.running and self.mode_seg.index() == 0:
            self._refresh_apps()

    def _pid_alive(self, pid: int) -> bool:
        try:
            return psutil.pid_exists(pid)
        except Exception:
            return True

    def _status(self, text: str, color: str = T.DIM):
        self.status_label.setText(text)
        self.status_label.setStyleSheet(f"color: {color}; font-size: 11px;")
        self.status_dot.set_color(color)

    # ----------------------------------------------------------------- close
    def _save_state(self):
        try:
            self.cfg["geometry"] = bytes(self.saveGeometry().toBase64()).decode()
            self.cfg["gains"] = [float(x) for x in self.dsp.gains()]
            self.cfg["freqs"] = [float(x) for x in self.dsp.freqs]
            config.save(self.cfg)
        except Exception:
            pass

    def closeEvent(self, event):
        to_tray = self.tray_icon is not None and not self.quit_on_close
        if not to_tray:
            try:
                self._stop()
            except Exception:
                pass
        self._save_state()

        if to_tray:
            # Keep the audio chain alive: the window hides, the logo stays.
            event.ignore()
            self.hide()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                self.tray_icon.showMessage(
                    "EarsDesk is still running",
                    "The logo stays in the notification area. "
                    "Click it to reopen, or use Quit to exit.",
                    self.tray_icon.icon(),
                    4000,
                )
            return

        event.accept()

