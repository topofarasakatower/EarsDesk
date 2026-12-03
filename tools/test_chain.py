"""End-to-end check of the cable-free chain, with the output muted."""
import math
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from earsdesk.apps import Attenuator  # noqa: E402  (imports comtypes first)
import soundcard as sc  # noqa: E402
from pycaw.pycaw import AudioUtilities  # noqa: E402

from earsdesk.audio_io import ProcessCapture  # noqa: E402
from earsdesk.dsp import DSP  # noqa: E402
from earsdesk.engine import Engine  # noqa: E402
PY = sys.executable
TONE = str(ROOT / "poc" / "tone_wasapi.py")

ep = AudioUtilities.GetSpeakers().EndpointVolume
was_muted = bool(ep.GetMute())
ep.SetMute(1, None)
print("endpoint muted:", was_muted, "-> True", flush=True)

tone = None
att = None
eng = None
try:
    tone = subprocess.Popen([PY, TONE, "40"], stdout=subprocess.PIPE, text=True)
    print(tone.stdout.readline().strip(), flush=True)
    time.sleep(1.5)

    att = Attenuator(tone.pid, 0.02)
    ok = att.apply()
    print("attenuated:", ok, "sessions:", len(att.saved), flush=True)

    dsp = DSP()
    dsp.comp_db = 20 * math.log10(1 / 0.02)
    dsp.limiter = False
    dsp.auto_headroom = False
    eng = Engine(dsp)
    out = sc.default_speaker().name
    eng.start(ProcessCapture(tone.pid), out)
    print("output:", out, flush=True)

    peaks = []
    for i in range(25):
        time.sleep(0.1)
        m = eng.snapshot_meter()
        peaks.append(m["l"])
        if i % 5 == 0:
            print(f"  t={i/10:.1f}s status={eng.status} peak={m['l']:.3f}", flush=True)
    print("status:", eng.status, "detail:", eng.detail, flush=True)
    print("max peak:", round(max(peaks), 4), "(expect ~0.35)", flush=True)
finally:
    if eng:
        eng.stop()
    if att:
        att.restore()
        print("volume restored", flush=True)
    if tone:
        tone.terminate()
    ep.SetMute(1 if was_muted else 0, None)
    print("endpoint mute restored to", was_muted, flush=True)
