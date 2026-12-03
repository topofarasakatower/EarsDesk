"""Persisted settings in %APPDATA%\\EarsDesk\\config.json."""
from __future__ import annotations

import json
import os
from pathlib import Path

from .dsp import DEFAULT_FREQS

APP_DIR = Path(os.environ.get("APPDATA", Path.home())) / "EarsDesk"
CONFIG = APP_DIR / "config.json"

DEFAULTS = {
    "output": "",
    "mode": 0,
    "app_pid": 0,
    "app_name": "",
    "cable_device": "",
    "preset": "",
    "app_presets": {},
    "gains": [0.0] * 11,
    "freqs": [float(x) for x in DEFAULT_FREQS],
    "trim_db": 0.0,
    "limiter": True,
    "mono": False,
    "auto_headroom": True,
    "bypass": False,
    "attenuation": 0.02,
    "autostart": False,
    "geometry": "",
}


def load() -> dict:
    cfg = dict(DEFAULTS)
    try:
        if CONFIG.exists():
            data = json.loads(CONFIG.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                cfg.update({k: v for k, v in data.items() if k in DEFAULTS})
    except Exception:
        pass
    return cfg


def save(cfg: dict):
    try:
        APP_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    except Exception:
        pass
