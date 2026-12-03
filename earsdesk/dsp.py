"""DSP core: 11-band parametric EQ, headroom, limiter, metering helpers."""
from __future__ import annotations

import threading

import numpy as np
from scipy.signal import lfilter

SR = 48000
BLOCK = 480  # 10 ms

# Band layout matches the Ears browser extension preset files:
#   [0] BASS macro (~88-108 Hz), [1] SUB macro (~37-48 Hz), [2..10] 10-band EQ
DEFAULT_FREQS = np.array(
    [108.0, 40.0, 80.0, 160.0, 320.0, 640.0, 1280.0, 2560.0, 5120.0, 10240.0, 20000.0]
)
DEFAULT_QS = np.full(11, 0.7071)
GAIN_LIMIT = 18.0


def peaking_coeffs(freq: float, gain_db: float, q: float, sr: int = SR):
    """RBJ cookbook peaking EQ, normalized so a0 == 1."""
    f = float(np.clip(freq, 10.0, sr * 0.49))
    A = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * np.pi * f / sr
    alpha = np.sin(w0) / (2.0 * max(q, 0.05))
    cw = np.cos(w0)
    b0 = 1.0 + alpha * A
    b1 = -2.0 * cw
    b2 = 1.0 - alpha * A
    a0 = 1.0 + alpha / A
    a1 = -2.0 * cw
    a2 = 1.0 - alpha / A
    return (b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0)


class DSP:
    """Stereo processing chain. Thread-safe parameter updates."""

    def __init__(self, sr: int = SR, channels: int = 2):
        self.sr = sr
        self.channels = channels
        self._lock = threading.Lock()
        self.freqs = DEFAULT_FREQS.copy()
        self.qs = DEFAULT_QS.copy()
        self._target = np.zeros(11)
        self._gains = np.zeros(11)
        self._zi = np.zeros((channels, 11, 2))
        self._coeffs = np.tile(np.array([1.0, 0.0, 0.0, 0.0, 0.0]), (11, 1))
        self._dirty = True
        self.trim_db = 0.0          # manual output trim
        self.comp_db = 0.0          # makeup for attenuated capture
        self.auto_headroom = True
        self.limiter = True
        self.mono = False
        self.bypass = False
        self._lim_gain = 1.0

    # ---------- parameters ----------
    def set_gains(self, gains, freqs=None):
        g = np.clip(np.asarray(gains, dtype=float), -GAIN_LIMIT, GAIN_LIMIT)
        with self._lock:
            self._target = g.copy()
            if freqs is not None:
                self.freqs = np.asarray(freqs, dtype=float).copy()

    def set_band(self, index: int, gain_db: float, freq: float | None = None):
        with self._lock:
            self._target[index] = float(np.clip(gain_db, -GAIN_LIMIT, GAIN_LIMIT))
            if freq is not None:
                self.freqs[index] = float(np.clip(freq, 25.0, 20000.0))

    def gains(self):
        with self._lock:
            return self._target.copy()

    def snapshot(self):
        with self._lock:
            return {
                "gains": self._target.copy(),
                "freqs": self.freqs.copy(),
                "qs": self.qs.copy(),
            }

    def reset_state(self):
        self._zi[:] = 0.0
        self._lim_gain = 1.0

    # ---------- processing ----------
    def process(self, block: np.ndarray) -> np.ndarray:
        """block: (frames, channels) float32 -> same shape float32."""
        n = block.shape[0]
        with self._lock:
            target = self._target.copy()
            freqs = self.freqs.copy()
            qs = self.qs.copy()
            trim = self.trim_db
            comp = self.comp_db
            auto = self.auto_headroom
            limiter = self.limiter
            mono = self.mono
            bypass = self.bypass

        if bypass:
            return block.astype(np.float32, copy=False)

        # smooth gains (one-pole, ~20 ms) and rebuild coefficients when moving
        self._gains += (target - self._gains) * 0.35
        if np.max(np.abs(target - self._gains)) < 0.005:
            self._gains = target.copy()
        self._dirty = True
        if self._dirty:
            self._coeffs = np.array(
                [peaking_coeffs(freqs[i], self._gains[i], qs[i], self.sr) for i in range(11)]
            )
            self._dirty = False

        x = np.ascontiguousarray(block, dtype=np.float64).T  # (ch, n)
        if x.shape[0] == 1:
            x = np.vstack([x, x])

        for i in range(11):
            b0, b1, b2, a1, a2 = self._coeffs[i]
            b = (b0, b1, b2)
            a = (1.0, a1, a2)
            for ch in range(self.channels):
                x[ch], self._zi[ch, i] = lfilter(b, a, x[ch], zi=self._zi[ch, i])

        headroom = -min(6.0, float(max(0.0, np.max(self._gains))) * 0.3) if auto else 0.0
        gain = 10.0 ** ((headroom + trim + comp) / 20.0)
        x *= gain

        if mono:
            m = x.mean(axis=0, keepdims=True)
            x = np.repeat(m, self.channels, axis=0)

        if limiter:
            peak = float(np.max(np.abs(x))) if n else 0.0
            target_g = min(1.0, 0.97 / peak) if peak > 0.97 else 1.0
            if target_g < self._lim_gain:
                self._lim_gain = target_g          # instant attack
            else:
                self._lim_gain += (target_g - self._lim_gain) * 0.02  # slow release
            x *= self._lim_gain

        return np.ascontiguousarray(x.T, dtype=np.float32)

    # ---------- analysis ----------
    def magnitude_db(self, freqs_hz: np.ndarray) -> np.ndarray:
        """Combined EQ response in dB for plotting."""
        with self._lock:
            g = self._target.copy()
            f0 = self.freqs.copy()
            qs = self.qs.copy()
        w = 2.0 * np.pi * np.asarray(freqs_hz, dtype=float) / self.sr
        z = np.exp(-1j * w)
        z2 = z * z
        total = np.ones_like(w, dtype=complex)
        for i in range(11):
            b0, b1, b2, a1, a2 = peaking_coeffs(f0[i], g[i], qs[i], self.sr)
            total *= (b0 + b1 * z + b2 * z2) / (1.0 + a1 * z + a2 * z2)
        return 20.0 * np.log10(np.maximum(np.abs(total), 1e-6))


def spectrum_db(mono: np.ndarray, sr: int = SR, n_bins: int = 64) -> np.ndarray:
    """Log-spaced spectrum magnitudes in dBFS."""
    n = len(mono)
    if n < 256:
        return np.full(n_bins, -90.0)
    win = np.hanning(n)
    spec = np.abs(np.fft.rfft(mono * win)) / (n * 0.5)
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    edges = np.geomspace(24.0, 19000.0, n_bins + 1)
    idx = np.searchsorted(freqs, edges)
    out = np.full(n_bins, 1e-9)
    for i in range(n_bins):
        a, b = idx[i], max(idx[i + 1], idx[i] + 1)
        if a < len(spec):
            out[i] = float(np.max(spec[a:b]))
    return 20.0 * np.log10(np.maximum(out, 1e-9))
