"""Audio sources: per-process loopback (no cable), device loopback, demo loop."""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import threading
import time
from collections import deque

import numpy as np

SR = 48000

# ---------------------------------------------------------------- WASAPI glue
sys_coinit_done = False


def _init_com():
    global sys_coinit_done
    if sys_coinit_done:
        return
    import sys

    sys.coinit_flags = 0
    sys_coinit_done = True


_init_com()

import comtypes  # noqa: E402
from comtypes import COMMETHOD, GUID, HRESULT, IUnknown  # noqa: E402

ole32 = ctypes.WinDLL("ole32")
mmdevapi = ctypes.WinDLL("Mmdevapi.dll")
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


class WAVEFORMATEX(ctypes.Structure):
    _fields_ = [
        ("wFormatTag", wt.WORD),
        ("nChannels", wt.WORD),
        ("nSamplesPerSec", wt.DWORD),
        ("nAvgBytesPerSec", wt.DWORD),
        ("nBlockAlign", wt.WORD),
        ("wBitsPerSample", wt.WORD),
        ("cbSize", wt.WORD),
    ]


class BLOB(ctypes.Structure):
    _fields_ = [("cbSize", wt.ULONG), ("pBlobData", ctypes.POINTER(ctypes.c_byte))]


class PROPVARIANT(ctypes.Structure):
    _fields_ = [
        ("vt", wt.USHORT),
        ("r1", wt.USHORT),
        ("r2", wt.USHORT),
        ("r3", wt.USHORT),
        ("blob", BLOB),
    ]


class PROC_LOOPBACK_PARAMS(ctypes.Structure):
    _fields_ = [("TargetProcessId", wt.DWORD), ("ProcessLoopbackMode", ctypes.c_int)]


class ACTIVATION_PARAMS(ctypes.Structure):
    _fields_ = [("ActivationType", ctypes.c_int), ("p", PROC_LOOPBACK_PARAMS)]


IID_IAudioClient = GUID("{1CB9AD4C-DBFA-4c32-B178-C2F568A703B2}")
IID_IAudioCaptureClient = GUID("{C8ADBD64-E71E-48a0-A4DE-185C395CD317}")


class IAudioCaptureClient(IUnknown):
    _iid_ = IID_IAudioCaptureClient
    _methods_ = [
        COMMETHOD([], HRESULT, "GetBuffer",
                  (["out"], ctypes.POINTER(ctypes.POINTER(ctypes.c_byte)), "ppData"),
                  (["out"], ctypes.POINTER(wt.UINT), "pNumFramesToRead"),
                  (["out"], ctypes.POINTER(wt.DWORD), "pdwFlags"),
                  (["out"], ctypes.POINTER(ctypes.c_ulonglong), "pu64DevicePosition"),
                  (["out"], ctypes.POINTER(ctypes.c_ulonglong), "pu64QPCPosition")),
        COMMETHOD([], HRESULT, "ReleaseBuffer", (["in"], wt.UINT, "NumFramesRead")),
        COMMETHOD([], HRESULT, "GetNextPacketSize",
                  (["out"], ctypes.POINTER(wt.UINT), "pNumFramesInNextPacket")),
    ]


class IAudioClient(IUnknown):
    _iid_ = IID_IAudioClient
    _methods_ = [
        COMMETHOD([], HRESULT, "Initialize",
                  (["in"], ctypes.c_int, "ShareMode"),
                  (["in"], wt.DWORD, "StreamFlags"),
                  (["in"], ctypes.c_longlong, "hnsBufferDuration"),
                  (["in"], ctypes.c_longlong, "hnsPeriodicity"),
                  (["in"], ctypes.POINTER(WAVEFORMATEX), "pFormat"),
                  (["in"], ctypes.POINTER(GUID), "AudioSessionGuid")),
        COMMETHOD([], HRESULT, "GetBufferSize", (["out"], ctypes.POINTER(wt.UINT), "p")),
        COMMETHOD([], HRESULT, "GetStreamLatency",
                  (["out"], ctypes.POINTER(ctypes.c_longlong), "p")),
        COMMETHOD([], HRESULT, "GetCurrentPadding",
                  (["out"], ctypes.POINTER(wt.UINT), "p")),
        COMMETHOD([], HRESULT, "IsFormatSupported",
                  (["in"], ctypes.c_int, "ShareMode"),
                  (["in"], ctypes.POINTER(WAVEFORMATEX), "pFormat"),
                  (["out"], ctypes.POINTER(ctypes.POINTER(WAVEFORMATEX)), "ppClosestMatch")),
        COMMETHOD([], HRESULT, "GetMixFormat",
                  (["out"], ctypes.POINTER(ctypes.POINTER(WAVEFORMATEX)), "ppFormat")),
        COMMETHOD([], HRESULT, "GetDevicePeriod",
                  (["out"], ctypes.POINTER(ctypes.c_longlong), "pDefault"),
                  (["out"], ctypes.POINTER(ctypes.c_longlong), "pMinimum")),
        COMMETHOD([], HRESULT, "Start"),
        COMMETHOD([], HRESULT, "Stop"),
        COMMETHOD([], HRESULT, "Reset"),
        COMMETHOD([], HRESULT, "SetEventHandle", (["in"], wt.HANDLE, "h")),
        COMMETHOD([], HRESULT, "GetService",
                  (["in"], ctypes.POINTER(GUID), "riid"),
                  (["out"], ctypes.POINTER(ctypes.POINTER(IUnknown)), "ppv")),
    ]


class IActivateAudioInterfaceAsyncOperation(IUnknown):
    _iid_ = GUID("{72A22D78-CDE4-431D-B8CC-843A71199B6D}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetActivateResult",
                  (["out"], ctypes.POINTER(HRESULT), "activateResult"),
                  (["out"], ctypes.POINTER(ctypes.POINTER(IUnknown)), "activatedInterface")),
    ]


class IActivateAudioInterfaceCompletionHandler(IUnknown):
    _iid_ = GUID("{41D949AB-9862-444A-80F6-C261334DA5EB}")
    _methods_ = [
        COMMETHOD([], HRESULT, "ActivateCompleted",
                  (["in"], ctypes.POINTER(IActivateAudioInterfaceAsyncOperation), "op")),
    ]


class IAgileObject(IUnknown):
    _iid_ = GUID("{94EA2B94-E9CC-49E0-C0FF-EE64CA8F5B90}")
    _methods_ = []


class _Handler(comtypes.COMObject):
    _com_interfaces_ = [IActivateAudioInterfaceCompletionHandler, IAgileObject]

    def __init__(self):
        super().__init__()
        self.done = threading.Event()
        self.result = None

    def IActivateAudioInterfaceCompletionHandler_ActivateCompleted(self, this, op):
        try:
            self.result = op
        finally:
            self.done.set()
        return 0


mmdevapi.ActivateAudioInterfaceAsync.restype = HRESULT
mmdevapi.ActivateAudioInterfaceAsync.argtypes = [
    wt.LPCWSTR,
    ctypes.POINTER(GUID),
    ctypes.POINTER(PROPVARIANT),
    ctypes.c_void_p,
    ctypes.POINTER(ctypes.POINTER(IActivateAudioInterfaceAsyncOperation)),
]

SHARED = 0
FLAG_LOOPBACK = 0x00020000
FLAG_EVENT = 0x00040000
FLAG_AUTOCONVERT = 0x80000000
VAD_PROCESS_LOOPBACK = "VAD\\Process_Loopback"
MODE_INCLUDE_TREE = 0


def _make_format(sr=SR, ch=2):
    f = WAVEFORMATEX()
    f.wFormatTag = 3  # IEEE float
    f.nChannels = ch
    f.nSamplesPerSec = sr
    f.wBitsPerSample = 32
    f.nBlockAlign = ch * 4
    f.nAvgBytesPerSec = sr * f.nBlockAlign
    f.cbSize = 0
    return f


def _activate_process_loopback(pid: int):
    params = ACTIVATION_PARAMS(1, PROC_LOOPBACK_PARAMS(pid, MODE_INCLUDE_TREE))
    pv = PROPVARIANT()
    pv.vt = 65  # VT_BLOB
    pv.blob.cbSize = ctypes.sizeof(params)
    pv.blob.pBlobData = ctypes.cast(ctypes.byref(params), ctypes.POINTER(ctypes.c_byte))

    handler = _Handler()
    op = ctypes.POINTER(IActivateAudioInterfaceAsyncOperation)()
    hr = mmdevapi.ActivateAudioInterfaceAsync(
        VAD_PROCESS_LOOPBACK,
        ctypes.byref(IID_IAudioClient),
        ctypes.byref(pv),
        ctypes.cast(handler._com_pointers_[IUnknown._iid_], ctypes.c_void_p),
        ctypes.byref(op),
    )
    if hr < 0:
        raise OSError(f"ActivateAudioInterfaceAsync 0x{hr & 0xFFFFFFFF:08X}")
    if not handler.done.wait(5):
        raise TimeoutError("audio activation timed out")
    activate_hr, unk = op.GetActivateResult()
    if activate_hr < 0:
        raise OSError(f"GetActivateResult 0x{activate_hr & 0xFFFFFFFF:08X}")
    return unk.QueryInterface(IAudioClient)


class ProcessCapture:
    """Captures the audio of one process tree (no virtual cable needed)."""

    kind = "process"

    def __init__(self, pid: int, sr: int = SR, channels: int = 2):
        self.pid = pid
        self.sr = sr
        self.channels = channels
        self._client = None
        self._cap = None
        self._event = None
        self._buf = deque()
        self._buf_frames = 0
        self._fmt = _make_format(sr, channels)
        self.error = None

    def start(self):
        self._client = _activate_process_loopback(self.pid)
        self._event = kernel32.CreateEventW(None, False, False, None)
        self._client.Initialize(
            SHARED, FLAG_LOOPBACK | FLAG_EVENT | FLAG_AUTOCONVERT, 0, 0,
            ctypes.pointer(self._fmt), None,
        )
        self._client.SetEventHandle(self._event)
        self._cap = self._client.GetService(IID_IAudioCaptureClient).QueryInterface(
            IAudioCaptureClient
        )
        self._client.Start()

    def _drain(self) -> int:
        got = 0
        while True:
            try:
                n = self._cap.GetNextPacketSize()
            except Exception as exc:  # stream died (app closed / device change)
                self.error = str(exc)
                return got
            if not n:
                return got
            data, nframes, flags, _, _ = self._cap.GetBuffer()
            try:
                if nframes:
                    size = nframes * self._fmt.nBlockAlign
                    if flags & 0x2:  # silent packet
                        arr = np.zeros((nframes, self.channels), dtype=np.float32)
                    else:
                        raw = ctypes.string_at(data, size)
                        arr = np.frombuffer(raw, dtype=np.float32).reshape(
                            nframes, self.channels
                        ).copy()
                    self._buf.append(arr)
                    self._buf_frames += nframes
                    got += nframes
            finally:
                self._cap.ReleaseBuffer(nframes)

    def read(self, frames: int) -> np.ndarray:
        if self.error:
            raise OSError(self.error)
        deadline = time.perf_counter() + 0.05
        while self._buf_frames < frames and time.perf_counter() < deadline:
            if not self._drain():
                kernel32.WaitForSingleObject(self._event, 15)
        if self._buf_frames < frames:
            return np.zeros((frames, self.channels), dtype=np.float32)
        out = []
        need = frames
        while need > 0:
            head = self._buf[0]
            take = min(need, len(head))
            out.append(head[:take])
            if take == len(head):
                self._buf.popleft()
            else:
                self._buf[0] = head[take:]
            self._buf_frames -= take
            need -= take
        return np.concatenate(out, axis=0)

    def stop(self):
        try:
            if self._client:
                self._client.Stop()
        except Exception:
            pass
        self._client = None
        self._cap = None
        if self._event:
            kernel32.CloseHandle(self._event)
            self._event = None


class DeviceCapture:
    """Loopback capture of a playback device (virtual cable, or whole endpoint)."""

    kind = "device"

    def __init__(self, device_name: str, sr: int = SR, channels: int = 2, block: int = 480):
        self.device_name = device_name
        self.sr = sr
        self.channels = channels
        self.block = block
        self._rec = None
        self.error = None

    def start(self):
        import soundcard as sc

        mic = sc.get_microphone(self.device_name, include_loopback=True)
        self._rec = mic.recorder(samplerate=self.sr, channels=self.channels,
                                 blocksize=self.block)
        self._rec.__enter__()

    def read(self, frames: int) -> np.ndarray:
        try:
            data = self._rec.record(numframes=frames)
        except Exception as exc:
            self.error = str(exc)
            raise OSError(self.error)
        if data.ndim == 1:
            data = np.column_stack([data] * self.channels)
        return np.ascontiguousarray(data[:, : self.channels], dtype=np.float32)

    def stop(self):
        if self._rec is not None:
            try:
                self._rec.__exit__(None, None, None)
            except Exception:
                pass
            self._rec = None


class DemoSource:
    """Built-in 4 second synth loop so the EQ is usable without any routing."""

    kind = "demo"

    def __init__(self, sr: int = SR, channels: int = 2):
        self.sr = sr
        self.channels = channels
        self.error = None
        self._pos = 0
        self._loop = self._build()

    def _build(self) -> np.ndarray:
        sr = self.sr
        beats = 8
        beat = 0.5
        n = int(sr * beats * beat)
        t = np.arange(n) / sr
        mix = np.zeros(n)

        def add(sig, at, amp=1.0):
            i = int(at * sr)
            j = min(n, i + len(sig))
            if i < n:
                mix[i:j] += sig[: j - i] * amp

        # kick on every beat
        for b in range(beats):
            k = np.arange(int(0.28 * sr)) / sr
            f = 118 * np.exp(-k * 26) + 42
            kick = np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-k * 9.5)
            add(kick.astype(np.float32), b * beat, 0.9)

        # sub bass line: A1 A1 C2 G1, two beats each
        notes = [55.0, 55.0, 65.41, 49.0]
        for i, f in enumerate(notes):
            dur = beat * 2
            k = np.arange(int(dur * sr)) / sr
            env = np.minimum(1.0, k * 90) * np.exp(-k * 1.2)
            sig = (np.sin(2 * np.pi * f * k) * 0.7
                   + np.sin(2 * np.pi * f * 2 * k) * 0.2
                   + np.sin(2 * np.pi * f * 3 * k) * 0.08)
            add((sig * env).astype(np.float32), i * dur, 0.55)

        # hats on off-beats
        rng = np.random.default_rng(7)
        for b in range(beats * 2):
            k = np.arange(int(0.07 * sr)) / sr
            noise = rng.standard_normal(len(k)).astype(np.float32)
            noise = np.diff(noise, prepend=0.0)  # crude high pass
            hat = noise * np.exp(-k * 55) * 0.10
            add(hat.astype(np.float32), b * beat / 2 + beat / 4, 1.0)

        # pad chord Am, slow swell
        k = np.arange(n) / sr
        pad_env = np.minimum(1.0, k / 0.8) * np.minimum(1.0, (n / sr - k) / 0.8)
        pad = sum(np.sin(2 * np.pi * f * k + p) for f, p in
                  [(220.0, 0.0), (261.63, 1.1), (329.63, 2.2)]) / 3.0
        mix += (pad * pad_env * 0.10).astype(np.float32)

        peak = float(np.max(np.abs(mix))) or 1.0
        mix = (mix / peak * 0.55).astype(np.float32)
        left = mix
        right = np.roll(mix, int(0.0006 * sr)) * 0.98
        return np.ascontiguousarray(np.column_stack([left, right]), dtype=np.float32)

    def start(self):
        self._pos = 0

    def read(self, frames: int) -> np.ndarray:
        n = len(self._loop)
        idx = (np.arange(self._pos, self._pos + frames) % n)
        self._pos = (self._pos + frames) % n
        return np.ascontiguousarray(self._loop[idx], dtype=np.float32)

    def stop(self):
        pass


# ------------------------------------------------------------------ discovery
CABLE_HINTS = ("cable output", "vb-audio", "voicemeeter", "virtual audio cable",
               "line 1 (virtual", "cable input")


def list_outputs() -> list[str]:
    import soundcard as sc

    return [s.name for s in sc.all_speakers()]


def find_cable() -> str | None:
    for name in list_outputs():
        low = name.lower()
        if any(h in low for h in CABLE_HINTS):
            return name
    return None


def list_loopback_inputs() -> list[str]:
    import soundcard as sc

    return [m.name for m in sc.all_microphones(include_loopback=True)]
