"""Realtime audio thread: source -> DSP -> chosen output device."""
from __future__ import annotations

import threading
import time

import numpy as np

from .dsp import BLOCK, SR, spectrum_db


class Engine:
    def __init__(self, dsp):
        self.dsp = dsp
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self.source = None
        self.output_name = ""
        self.status = "idle"      # idle | starting | running | error
        self.detail = ""
        self.started_at = 0.0
        self.meter = {
            "l": 0.0, "r": 0.0, "peak": 0.0,
            "spec": np.full(64, -90.0),
            "silent_for": 0.0,
        }

    # ------------------------------------------------------------------
    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def start(self, source, output_name: str):
        self.stop()
        self._stop.clear()
        self.source = source
        self.output_name = output_name
        self.status = "starting"
        self.detail = ""
        self.started_at = time.time()
        self.dsp.reset_state()
        self._thread = threading.Thread(target=self._run, args=(source, output_name),
                                        daemon=True, name="EarsDeskAudio")
        self._thread.start()

    def stop(self, join: bool = True):
        self._stop.set()
        if self._thread and join:
            self._thread.join(timeout=2.0)
        self._thread = None
        self.status = "idle"
        self.detail = ""

    def set_output(self, name: str):
        self.output_name = name

    def snapshot_meter(self):
        with self._lock:
            return {
                "l": self.meter["l"], "r": self.meter["r"],
                "peak": self.meter["peak"], "spec": self.meter["spec"].copy(),
                "silent_for": self.meter["silent_for"],
            }

    # ------------------------------------------------------------------
    def _run(self, source, output_name: str):
        import comtypes

        try:
            comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        except Exception:
            pass
        try:
            import soundcard as sc

            speaker = sc.get_speaker(output_name)
            if speaker is None:
                raise RuntimeError(f"Output device not found: {output_name}")
            source.start()
            self.status = "running"
            spec_buf = np.zeros(2048, dtype=np.float32)
            frames = 0
            silent_blocks = 0
            with speaker.player(samplerate=SR, channels=2, blocksize=BLOCK) as player:
                while not self._stop.is_set():
                    block = source.read(BLOCK)
                    out = self.dsp.process(block)
                    player.play(out)
                    frames += len(out)
                    spec_buf = np.roll(spec_buf, -len(out))
                    spec_buf[-len(out):] = out.mean(axis=1)
                    if frames % (BLOCK * 3) < BLOCK:
                        spec = spectrum_db(spec_buf, SR)
                    else:
                        spec = None
                    peak_l = float(np.max(np.abs(out[:, 0]))) if len(out) else 0.0
                    peak_r = float(np.max(np.abs(out[:, 1]))) if len(out) else 0.0
                    if max(peak_l, peak_r) < 1e-4:
                        silent_blocks += 1
                    else:
                        silent_blocks = 0
                    with self._lock:
                        self.meter["l"] = peak_l
                        self.meter["r"] = peak_r
                        self.meter["peak"] = max(peak_l, peak_r)
                        self.meter["silent_for"] = silent_blocks * BLOCK / SR
                        if spec is not None:
                            self.meter["spec"] = spec
        except Exception as exc:
            self.status = "error"
            self.detail = str(exc)
        finally:
            try:
                if self.source is not None:
                    self.source.stop()
            except Exception:
                pass
            if self.status != "error":
                self.status = "idle"
