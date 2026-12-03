"""Discover playing apps and attenuate their sessions for cable-free routing."""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

import comtypes
import psutil
from pycaw.api.audioclient import ISimpleAudioVolume
from pycaw.api.audiopolicy import IAudioSessionControl2
from pycaw.constants import AudioDeviceState
from pycaw.pycaw import AudioUtilities

APP_DIR = Path(os.environ.get("APPDATA", Path.home())) / "EarsDesk"
JOURNAL = APP_DIR / "attenuation.json"

STATE_NAMES = {0: "inactive", 1: "active", 2: "expired"}


@dataclass
class Session:
    pid: int
    device: str
    identifier: str
    volume: float
    muted: bool
    state: int
    _vol: object = field(default=None, repr=False)
    _ctl: object = field(default=None, repr=False)


@dataclass
class AppInfo:
    pid: int
    name: str
    exe: str | None
    volume: float
    state: int
    sessions: int = 1


def _iter_raw():
    for dev in AudioUtilities.GetAllDevices():
        if dev.state != AudioDeviceState.Active:
            continue
        try:
            mgr = dev.AudioSessionManager
            enum = mgr.GetSessionEnumerator()
            count = enum.GetCount()
        except Exception:
            continue
        for i in range(count):
            try:
                ctl = enum.GetSession(i)
                c2 = ctl.QueryInterface(IAudioSessionControl2)
                pid = int(c2.GetProcessId())
                vol = ctl.QueryInterface(ISimpleAudioVolume)
                yield dev.FriendlyName, pid, c2, vol
            except Exception:
                continue


def iter_sessions() -> list[Session]:
    out = []
    for device, pid, ctl, vol in _iter_raw():
        try:
            out.append(Session(
                pid=pid,
                device=device,
                identifier=str(ctl.GetSessionInstanceIdentifier()),
                volume=float(vol.GetMasterVolume()),
                muted=bool(vol.GetMute()),
                state=int(ctl.GetState()),
                _vol=vol,
                _ctl=ctl,
            ))
        except Exception:
            continue
    return out


def _proc_info(pid: int) -> tuple[str, str | None]:
    try:
        p = psutil.Process(pid)
        try:
            exe = p.exe()
        except Exception:
            exe = None
        return p.name(), exe
    except Exception:
        return f"PID {pid}", None


def list_apps(include_idle: bool = True) -> list[AppInfo]:
    own = os.getpid()
    grouped: dict[int, AppInfo] = {}
    for s in iter_sessions():
        if s.pid <= 0 or s.pid == own:
            continue
        if not include_idle and s.state != 1:
            continue
        if s.pid in grouped:
            grouped[s.pid].sessions += 1
            if s.state == 1:
                grouped[s.pid].state = 1
            continue
        name, exe = _proc_info(s.pid)
        grouped[s.pid] = AppInfo(s.pid, name, exe, s.volume, s.state, 1)
    return sorted(grouped.values(), key=lambda a: (a.state != 1, a.name.lower()))


def _tree_pids(pid: int) -> set[int]:
    pids = {pid}
    try:
        p = psutil.Process(pid)
        pids.update(c.pid for c in p.children(recursive=True))
    except Exception:
        pass
    return pids


class Attenuator:
    """Lowers an app's session volume so its dry signal is inaudible.

    Process-loopback capture taps the stream *after* the session volume, so the
    capture stays intact and the DSP can make up the difference. The original
    dry path keeps playing at ~-34 dB, which is effectively inaudible and keeps
    the capture alive (a hard mute would silence the tap too).
    """

    def __init__(self, pid: int, level: float = 0.02):
        self.pid = pid
        self.level = max(0.004, min(0.25, float(level)))
        self.saved: dict[str, tuple[float, bool]] = {}
        self.applied = False
        self.error: str | None = None

    def _pids(self) -> set[int]:
        return _tree_pids(self.pid)

    def apply(self) -> bool:
        pids = self._pids()
        for s in iter_sessions():
            if s.pid not in pids:
                continue
            if s.muted or s.volume <= 0.0005:
                # Respect a deliberate mute: the tap would be silent anyway.
                continue
            try:
                if s.identifier not in self.saved:
                    self.saved[s.identifier] = (s.volume, s.muted)
                target = max(0.004, min(0.25, s.volume * self.level))
                s._vol.SetMasterVolume(target, None)
            except Exception as exc:
                self.error = str(exc)
        self.applied = bool(self.saved)
        self._write_journal()
        return self.applied

    def refresh(self):
        """Catch sessions spawned after we started (Discord/Chrome do this)."""
        if not self.applied:
            return
        pids = self._pids()
        for s in iter_sessions():
            if s.pid not in pids or s.identifier in self.saved:
                continue
            if s.muted or s.volume <= 0.0005:
                continue
            try:
                self.saved[s.identifier] = (s.volume, s.muted)
                target = max(0.004, min(0.25, s.volume * self.level))
                s._vol.SetMasterVolume(target, None)
            except Exception:
                continue

    def restore(self):
        if not self.saved:
            return
        entries = dict(self.saved)
        self.saved = {}
        for s in iter_sessions():
            if s.identifier in entries:
                vol, muted = entries.pop(s.identifier)
                try:
                    s._vol.SetMasterVolume(vol, None)
                    s._vol.SetMute(1 if muted else 0, None)
                except Exception:
                    continue
        # sessions that vanished: nothing to do
        self.applied = False
        self._clear_journal()

    # ---- crash safety
    def _write_journal(self):
        try:
            APP_DIR.mkdir(parents=True, exist_ok=True)
            JOURNAL.write_text(json.dumps({
                "pid": self.pid,
                "level": self.level,
                "entries": [{"id": k, "volume": v[0], "muted": v[1]}
                            for k, v in self.saved.items()],
                "at": time.time(),
            }), encoding="utf-8")
        except Exception:
            pass

    def _clear_journal(self):
        try:
            if JOURNAL.exists():
                JOURNAL.unlink()
        except Exception:
            pass


def recover_pending() -> int:
    """Restore volumes left behind by a crash. Returns restored session count."""
    if not JOURNAL.exists():
        return 0
    try:
        data = json.loads(JOURNAL.read_text(encoding="utf-8"))
        wanted = {e["id"]: (e["volume"], e["muted"]) for e in data.get("entries", [])}
    except Exception:
        JOURNAL.unlink(missing_ok=True)
        return 0
    restored = 0
    for s in iter_sessions():
        if s.identifier in wanted:
            vol, muted = wanted.pop(s.identifier)
            try:
                s._vol.SetMasterVolume(vol, None)
                s._vol.SetMute(1 if muted else 0, None)
                restored += 1
            except Exception:
                pass
    JOURNAL.unlink(missing_ok=True)
    return restored
