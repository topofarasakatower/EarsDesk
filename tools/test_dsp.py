"""Offline DSP sanity checks (no audio device touched)."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from earsdesk.dsp import DSP, GAIN_LIMIT, spectrum_db  # noqa: E402

d = DSP()
d.set_gains([0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
x = (np.random.default_rng(1).standard_normal((4800, 2)) * 0.1).astype(np.float32)
y = d.process(x)
assert y.shape == x.shape and y.dtype == np.float32
assert np.isfinite(y).all()
print("flat peak", float(np.abs(y).max()))

d.set_gains([10, 15, 0, 0, 0, 0, 0, 0, 0, 0, 0])
for _ in range(12):
    y = d.process(x)
print("boosted peak", float(np.abs(y).max()), "comp", d.comp_db)
assert np.isfinite(y).all()

f = np.array([20.0, 37.0, 40.0, 60.0, 108.0, 500.0, 5000.0, 19000.0])
print("response", np.round(d.magnitude_db(f), 2))

# attenuated capture: 2% level + makeup must restore the original level
d2 = DSP()
d2.comp_db = 20 * np.log10(1 / 0.02)
d2.auto_headroom = False
d2.limiter = False
quiet = (np.sin(2 * np.pi * 440 * np.arange(4800) / 48000) * 0.35 * 0.02).astype(np.float32)
q = np.column_stack([quiet, quiet])
out = d2.process(q)
print("makeup peak", float(np.abs(out).max()), "(expect ~0.35)")
assert abs(float(np.abs(out).max()) - 0.35) < 0.01

print("spectrum bins", spectrum_db(np.zeros(2048, dtype=np.float32)).shape)
print("DSP OK")
